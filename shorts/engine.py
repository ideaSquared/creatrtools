"""Turn a long video into captioned vertical shorts. Everything runs on this computer.

    python -m shorts.engine video.mp4 [--pack tarkov] [--count 12] [--claude] [--redo]      only pick the clips
    python -m shorts.engine <data folder>/shorts/<video name> --export 3                     render clip 3

Writes <data folder>/shorts/<video name>/: clips.json (each clip's times, captions and look), and 1.mp4, 2.mp4, ... as they are exported.
"""
import argparse, functools, glob, hashlib, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import paths
from shorts import look, moments, pack as packs, screen, titles

HERE = Path(__file__).parent
OUT = paths.DATA / 'shorts'
NAMES = paths.DATA / 'names.txt'         # optional: names it should listen for, in every video
MODEL = 'large-v3-turbo'
RATE = 16000
GAME_TOP, GAME = 330, 1200              # where play goes, over a blurred copy: full width, down to the captions
HUD_TOP, HUD_GAME = 255, 1665           # the same when there are HUD pieces to put above it: down to the bottom, shaded
SQUARE_TOP = 320                        # menus are centred in the square that starts here
CARD_TIME = 2.5                         # how long the end of a raid stays up
CARD_MARGIN = 285                       # captions go lower while it is up
# Sound: less rumble, shouts and gunfire brought nearer to talking, then the loudness YouTube plays at, with peaks kept off the limit.
SOUND = 'highpass=f=70,acompressor=threshold=-24dB:ratio=4:attack=8:release=200:knee=6,loudnorm=I=-14:TP=-1.5:LRA=7,aresample=48000'
LOOK = 4                                # raise this when finished clips would look different, so that old exports are marked
SWEARS = re.compile(r"\b(?:(?:mother)?fuck\w*|(?:bull)?shit\w*|bitch\w*|cunts?|dick(?:s|head\w*)?|cock(?:s|sucker\w*)?|pussy|pussies|"
                    r"assholes?|bastards?|twats?|wank\w*)\b", re.I)
STYLE = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: Word,Bahnschrift,116,&H00E8EEEC,&H00070806,&H80000000,-1,1,8,0,2,120,180,MARGIN
Style: Now,Bahnschrift,116,&H00080E0C,&H0000A17A,&H0000A17A,-1,3,10,0,2,120,180,MARGIN

[Events]
Format: Layer, Start, End, Style, MarginV, Text
"""


def read_audio(video):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(video), '-vn', '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-'],
                         check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def loudness(audio):
    size = int(RATE * moments.STEP)
    blocks = audio[:len(audio) // size * size].reshape(-1, size)
    return 20 * np.log10(np.sqrt((blocks ** 2).mean(1)) + 1e-4)


def transcribe(audio, names):
    for d in glob.glob(sys.prefix + '/Lib/site-packages/nvidia/*/bin'):     # the GPU libraries pip put in the venv
        os.add_dll_directory(d)
        os.environ['PATH'] = d + ';' + os.environ['PATH']
    from faster_whisper import WhisperModel


    def hear(device, kind):
        found = WhisperModel(MODEL, device=device, compute_type=kind).transcribe(
            audio, language='en', word_timestamps=True, vad_filter=True, condition_on_previous_text=False,
            hotwords=names or None)[0]
        return [dict(w=w.word, s=round(float(w.start), 2), e=round(float(w.end), 2), p=round(float(w.probability), 2)) for s in found for w in s.words]
    try:
        return hear('cuda', 'int8_float16')
    except (RuntimeError, ValueError) as e:
        print('no GPU, using the processor (slower):', e)
        return hear('cpu', 'int8')


def stamp(t):
    c = max(0, round(t * 100))
    return f'{c // 360000}:{c // 6000 % 60:02}:{c // 100 % 60:02}.{c % 100:02}'


def mask(text):
    """fucking -> f*****g"""
    return SWEARS.sub(lambda m: m[0][0] + '*' * (len(m[0]) - 2) + m[0][-1], text)


@functools.cache
def encoder():
    """The graphics card's encoder if it works here, else the processor's."""
    test = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=1080x1920:d=0.1', '-c:v', 'h264_nvenc', '-f', 'null', '-'],
                          stderr=subprocess.DEVNULL)
    return (['-c:v', 'h264_nvenc', '-preset', 'p5', '-cq', '22', '-b:v', '0'] if test.returncode == 0
            else ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20'])


def picture(clip):
    """The ffmpeg filter, for a clip's layout.

    'auto' shows the middle of the game in raids, with the HUD pieces moved above it, and menus whole, on a blurred copy.
    'whole' shows all of it that way. 'fill' zooms in to fill the screen, which loses two thirds of the
    width. Input 1 is SHADE."""
    power = clip['lift'] if clip['brighten'] else 1
    bright = '' if power == 1 else ',hqdn3d=3:2:4:4,lutrgb=' + ':'.join(
        f"{c}='255*pow(val/255,{power})*min(1,(val+2)/14)'" for c in 'rgb')      # the last part keeps black black
    if clip['layout'] == 'fill':
        return f"[0:v]crop=ih*9/16:ih{bright},scale=1080:1920:flags=lanczos,setsar=1"
    raid = [] if clip['layout'] == 'whole' else clip['raid']
    when = '+'.join(f'between(t,{a},{b})' for a, b in raid) or '0'
    whole = "scale=1080:-2:flags=lanczos,setsar=1"
    back = f"crop=ih*9/16:ih,scale=270:480,boxblur=14:2{bright},scale=1080:1920,setsar=1"
    if when == '0':                                     # menus only, so skip the work for raids
        return (f"[0:v]scale=-2:1080,split[a][b];[a]{back}[back];[b]{whole}[whole];"
                f"[back][whole]overlay=0:{SQUARE_TOP}+(1080-h)/2")
    raid_only = any(a <= 0 and b >= clip['e'] - clip['s'] for a, b in raid)
    hud = clip['hud']
    top = look.HUD_BOTTOM if hud else 0                 # leave the game's own item bar out of the play area
    down, tall = (HUD_TOP, HUD_GAME) if hud else (GAME_TOP, GAME)
    high = 1080 - top
    wide = high * 1080 // tall // 2 * 2
    views = (['[c]'] if hud else ['[c]', '[a]']) + (['[h]'] if hud else []) + ([] if raid_only else ['[b]', '[d]'])
    parts = [f"[0:v]scale=-2:1080,split={len(views)}{''.join(views)}"]
    play = f"[c]crop={wide}:{high}:(iw-ow)/2:{top}{bright},scale=1080:{tall}:flags=lanczos,setsar=1"
    if hud:
        n = len(look.HUD)
        parts += [f"{play},pad=1080:1920:0:{down}:black[play]", "[play][1:v]overlay=format=gbrp,format=gbrp,split[under][lower]",
                  f"[h]split={n + 1}[board]" + ''.join(f'[h{i}]' for i in range(n)),
                  f"[board]scale=1080:{look.HUD_AREA},setsar=1,format=gbrp,drawbox=0:0:iw:ih:black:fill[board0]"]
        for i, (x, y, w, h, X, Y, W, H, black, gain) in enumerate(look.HUD):
            lut = ':'.join(f"{c}='clip((val-{black})*{gain},0,255)'" for c in 'rgb')
            # The middle value of a few frames: steadies the picture, and still changes at once when the game does.
            parts += [f"[h{i}]crop={w}:{h}:{x}:{y},format=gbrp,tmedian=radius=4,scale={W}:{H}:flags=lanczos,lutrgb={lut},setsar=1[p{i}]",
                      f"[board{i}][p{i}]overlay={X}:{Y}:format=gbrp[board{i + 1}]"]
        parts += [f"[under]crop=1080:{look.HUD_AREA}:0:0[upper]", f"[upper][board{n}]blend=all_mode=lighten[lit]", "[lower][lit]overlay=format=gbrp,format=yuv420p[raid]"]
    else:
        parts += [f"[a]{back}[back2]", f"{play}[play]", f"[back2][play]overlay=0:{down}[raid]"]
    if raid_only:
        return ';'.join(parts) + ";[raid]null"
    parts += [f"[d]{back}[back1]", f"[b]{whole}[whole]", f"[back1][whole]overlay=0:{SQUARE_TOP}+(1080-h)/2[menu]"]
    return ';'.join(parts) + f";[menu][raid]overlay=enable='{when}'"


def card(clip):
    """(kind, when it comes in) for the card at the end of a raid, or None."""
    end = clip.get('ended')
    if end and clip['card'] and clip['s'] <= end['at'] < clip['e'] - 0.5:
        return end['kind'], round(end['at'] - clip['s'], 2)


SHADE = ['-i', str(HERE / 'art/shade.png')]


def still(folder, clip):
    """The picture for the end of this clip's raid, drawn the first time it is needed."""
    project, end = load(folder), clip['ended']
    path = folder / f"end-{end['at']}.png"
    if not path.exists():
        packs.load(project.get('pack', 'tarkov')).card(project['video'], **end).save(path.with_suffix('.new'), 'PNG')
        os.replace(path.with_suffix('.new'), path)
    return path


def stamped(clip, folder):
    """(inputs, filter) that bring the end of the raid in over the picture. The preview in web/shorts.html does the same."""
    if not card(clip):
        return [], ''
    at = card(clip)[1]
    size = f"if(isnan(t),1,1+0.12*pow(clip(1-(t-{at})/0.25,0,1),3))"        # t is not known yet when ffmpeg sets up
    return (['-loop', '1', '-framerate', '60', '-t', str(at + CARD_TIME), '-i', str(still(folder, clip).resolve())],
            f"[laid];[2:v]format=rgba,fade=in:st={at}:d=0.12:alpha=1,fade=out:st={at + CARD_TIME - 0.2}:d=0.2:alpha=1,"
            f"scale=w='trunc(iw*{size})':h='trunc(ih*{size})':eval=frame[card];[laid][card]overlay=(W-w)/2:(H-h)/2:eof_action=pass:enable='gte(t,{at})'")


def spoken(caption, start, words):
    """When each word of a caption is said, from the clip's start. An edited caption can have more or fewer words than the
    transcript, and then its time is shared out by length. web/shorts.html does the same."""
    a, b, text = caption
    sizes = [len(w) + 1 for w in text.split()]
    said = [w['s'] - start for w in words if w['s'] >= start + a - 0.05 and w['e'] <= start + b + 0.05]
    if len(said) == len(sizes):
        return [a] + [min(max(t, a), b) for t in said[1:]]
    return [a + (b - a) * sum(sizes[:i]) / sum(sizes) for i in range(len(sizes))]


def render(video, clip, folder, n):
    """Make <n>.mp4 from the clip's own settings, so an edited clip renders the same way."""
    lines = []
    ending = card(clip)
    words = json.loads((folder / 'words.json').read_text(encoding='utf-8'))['words']
    for a, b, text in clip['captions']:
        text = (mask(text) if clip['mask'] else text).upper().replace('\\', '/').replace('{', '(').replace('}', ')')
        margin = CARD_MARGIN if ending and a < ending[1] + CARD_TIME and b > ending[1] else 0        # 0 is the style's own
        lines.append(f'Dialogue: 0,{stamp(a)},{stamp(b)},Word,{margin},{text}')
        said, times = text.split(), spoken((a, b, text), clip['s'], words) + [b]
        for i in range(len(said)):              # the same line again, with only the word being said showing
            line = ' '.join(f'{{\\alpha&H00&}}{w}{{\\alpha&HFF&}}' if i == j else w for j, w in enumerate(said))
            if stamp(times[i]) != stamp(times[i + 1]):
                lines.append(f'Dialogue: 1,{stamp(times[i])},{stamp(times[i + 1])},Now,{margin},{{\\alpha&HFF&}}{line}')
    (folder / f'{n}.ass').write_text(STYLE.replace('MARGIN', '560' if clip['layout'] == 'fill' else '400') + '\n'.join(lines) + '\n', encoding='utf-8')
    more, stamp_on = stamped(clip, folder)
    long = clip['e'] - clip['s'] + 0.25
    sound = f'{SOUND},afade=in:d=0.05,afade=out:st={long - 0.15:.2f}:d=0.15'        # no click at either end
    # Run inside the folder, so the captions path needs no escaping. Swap the new file in only once it is complete.
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(clip['s']), '-t', f'{long:.2f}',
                    '-i', str(video), *SHADE, *more, '-filter_complex', f'{picture(clip)}{stamp_on},ass={n}.ass[v]', '-map', '[v]', '-map', '0:a', '-af', sound,
                    *encoder(), '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart',
                    f'{n}.new.mp4'], check=True, cwd=folder)
    os.replace(folder / f'{n}.new.mp4', folder / f'{n}.mp4')


def trim(video, clip, start, end, words, pack):
    """Move the clip's start and end, in seconds from its start now. Captions stay on their words, and time added at
    either side gets captions from the transcript."""
    s, e = round(max(0, clip['s'] + start), 2), round(clip['s'] + end, 2)
    if (s, e) == (clip['s'], clip['e']):
        return clip
    moved = clip['s'] - s
    captions = [[max(0, a + moved), min(e - s, b + moved), t] for a, b, t in clip['captions'] if b + moved > 0.1 and a + moved < e - s - 0.1]
    if s < clip['s']:
        captions += moments.caption_groups(words, s, clip['s'])
    if e > clip['e']:
        captions += [[a + clip['e'] - s, b + clip['e'] - s, t] for a, b, t in moments.caption_groups(words, clip['e'], e)]
    return dict(clip, **pack.examine(video, s, e, clip['hud']), s=s, e=e,
                captions=sorted([round(a, 2), round(b, 2), t] for a, b, t in captions),
                hints=[dict(h, at=round(h['at'] + moved, 2)) for h in clip['hints']])


def load(folder):
    return json.loads((folder / 'clips.json').read_text(encoding='utf-8'))


def save(folder, project):
    (folder / 'clips.json').write_text(json.dumps(project, indent=1, ensure_ascii=False), encoding='utf-8')


def name(clip, words, pack):
    """A title for the clip, from what is said in it."""
    inside = [w for w in words if w['s'] >= clip['s'] - 0.01 and w['e'] <= clip['e'] + 0.01]
    return mask(titles.title(inside, clip['why']['ending'], pack.telling))


def thumbnail(video, clip):
    """A small JPEG of the finished clip's look, without captions, from the middle of its longest stretch of play."""
    a, b = max(clip['raid'], key=lambda r: r[1] - r[0], default=(0, clip['e'] - clip['s']))
    raid = [[0, clip['e'] - clip['s']]] if clip['raid'] else []         # ffmpeg counts from the moment it is asked for
    return subprocess.run(['ffmpeg', '-v', 'error', '-ss', f"{clip['s'] + (a + b) / 2:.2f}", '-i', str(video), *SHADE, '-filter_complex',
                           picture(dict(clip, raid=raid)) + ',scale=216:-2[v]', '-map', '[v]', '-frames:v', '1', '-c:v', 'mjpeg',
                           '-q:v', '4', '-f', 'image2pipe', '-'], check=True, stdout=subprocess.PIPE).stdout


def key(clip):
    """Changes when anything that shows in the finished clip changes."""
    return hashlib.sha1(json.dumps([clip[k] for k in ('s', 'e', 'captions', 'layout', 'brighten', 'mask', 'raid', 'hud', 'lift')] + [card(clip), LOOK]).encode()).hexdigest()


def exports(folder):
    """{clip number: key of the clip as it was last exported}"""
    f = folder / 'exports.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


def export(folder, n):
    """Render one clip as it is now."""
    project = load(folder)
    clip = project['clips'][n - 1]
    render(project['video'], clip, folder, n)
    (folder / 'exports.json').write_text(json.dumps({**exports(folder), str(n): key(clip)}), encoding='utf-8')
    return folder / f'{n}.mp4'


def analyse(video, folder, pack, say):
    """Everything that needs the whole video. Done once, then kept in the folder."""
    own = NAMES.read_text(encoding='utf-8').strip() if NAMES.exists() else ''
    names = ', '.join(filter(None, (own, pack.listen)))
    saved, rest = folder / 'words.json', folder / 'analysis.json'
    heard = json.loads(saved.read_text(encoding='utf-8')) if saved.exists() else {}
    known = json.loads(rest.read_text(encoding='utf-8')) if rest.exists() else {}
    listen = heard.get('names') != names                # the names list changed, so listen again
    if listen or not known:
        say('Reading the sound')
        audio = read_audio(video)
    if listen:
        say('Writing down what is said')
        heard = dict(names=names, words=transcribe(audio, names))
        saved.write_text(json.dumps(heard), encoding='utf-8')
    if not known:
        known = dict(levels=[round(float(x), 1) for x in loudness(audio)], pages={})
    if known.get('pack') != pack.id:
        say('Looking for what happens')
        known.update(pack=pack.id, endings=pack.find(video))
        rest.write_text(json.dumps(known), encoding='utf-8')
    return heard['words'], known


def make(video, count=12, claude=False, redo=False, say=print, pack='any'):
    """Pick the clips of one video, ready to look at in the app. Renders nothing. Returns the video's folder."""
    video = Path(video).resolve(strict=True)
    folder = OUT / video.stem[:60].strip(' .')
    if (folder / 'clips.json').exists() and not redo:
        raise SystemExit('This video is done already. Pick again to start over, which loses your edits.')
    folder.mkdir(parents=True, exist_ok=True)
    pack = packs.load(pack)
    words, known = analyse(video, folder, pack, say)
    say('Picking moments')
    sents = moments.sentences(words)
    if claude:
        from shorts import claude_pick
        clips = claude_pick.pick(sents, count)
    else:
        clips = moments.pick(sents, moments.excitement(known['levels']), count, known['endings'], pack.exciting)
    with ThreadPoolExecutor(2) as pool:
        seen = list(pool.map(lambda c: pack.examine(video, c['s'], c['e'], bool(known['endings'])), clips))
    for c, s in zip(clips, seen):
        if 'title' not in c:            # Claude gives its own
            c['title'] = name(c, words, pack)
        c.update(s, layout='auto', brighten=True, mask=True, card=True, ended=moments.ended(c['s'], c['e'], known['endings']),
                 captions=[[round(a, 2), round(b, 2), t] for a, b, t in moments.caption_groups(words, c['s'], c['e'])])
    say('Checking unsure words against the screen')
    for c, h in zip(clips, screen.hints(video, words, clips, known['pages'])):
        c['hints'] = h
    (folder / 'analysis.json').write_text(json.dumps(known), encoding='utf-8')
    (folder / 'exports.json').unlink(missing_ok=True)       # the numbers now mean other clips
    save(folder, dict(video=str(video), pack=pack.id, clips=clips))
    return folder


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video', type=Path, help='a video, or with --export its folder in the data folder')
    p.add_argument('--pack', default='any', choices=packs.every(), help='what kind of video it is')
    p.add_argument('--count', type=int, default=12)
    p.add_argument('--claude', action='store_true', help='let Claude pick, from the transcript (needs an API key, billed)')
    p.add_argument('--redo', action='store_true', help='pick again, losing any edits')
    p.add_argument('--export', type=int, metavar='N', help='render clip N')
    args = p.parse_args()
    if args.export:
        print('made', export(args.video, args.export))
        return
    folder = make(args.video, args.count, args.claude, args.redo, pack=args.pack)
    for n, c in enumerate(load(folder)['clips'], 1):
        print(f"{n}. {stamp(c['s'])} to {stamp(c['e'])}  {c.get('title', '')} {c['why']}\n   {c['text'][:160]}")
    print('in', folder)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
