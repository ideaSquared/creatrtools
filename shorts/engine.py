"""Turn a long video into captioned vertical shorts. Everything runs on this computer.

    python -m shorts.engine video.mp4 [--pack tarkov] [--count 12] [--claude] [--faster] [--redo]      only pick the clips
    python -m shorts.engine <data folder>/shorts/<video name> --export 3                     render clip 3

Writes <data folder>/shorts/<video name>/: clips.json (each clip's times, captions and look), and 1.mp4, 2.mp4, ... as they are exported.
The whole video with subtitles is long.mp4, and long.srt beside it.
"""
import argparse, functools, hashlib, json, math, os, re, subprocess, sys, types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import paths
import quiet
from shorts import claude_pick, downloads, fixes, look, moments, pack as packs, screen, styles, titles

HERE = Path(__file__).parent
OUT = paths.DATA / 'shorts'
NAMES = paths.DATA / 'names.txt'         # optional: names it should listen for, in every video
RATE = 16000
GAME_TOP, GAME = 330, 1200              # where play goes, over a blurred copy: full width, down to the captions
HUD_TOP, HUD_GAME = 255, 1665           # the same when there are HUD pieces to put above it: down to the bottom, shaded
SQUARE_TOP = 320                        # menus are centred in the square that starts here
CARD_TIME = 2.5                         # how long the end of a raid stays up
LONG_MENU = 5                           # menus longer than this, in seconds, are cut out
REACTION = 1                            # how much is kept after play stops, for the reaction to it
LEFT = 8                                # cut nothing if less than this would be left
CARD_MARGIN = 285                       # captions go lower while it is up
# Sound: less rumble, shouts and gunfire brought nearer to talking, then the loudness YouTube plays at, with peaks kept off the limit.
SOUND = 'highpass=f=70,acompressor=threshold=-24dB:ratio=4:attack=8:release=200:knee=6,loudnorm=I=-14:TP=-1.5:LRA=7,aresample=48000'
LOOK = 6                                # raise this when finished clips would look different, so that old exports are marked
SWEARS = re.compile(r"\b(?:(?:mother)?fuck\w*|(?:bull)?shit\w*|bitch\w*|cunts?|dick(?:s|head\w*)?|cock(?:s|sucker\w*)?|pussy|pussies|"
                    r"assholes?|bastards?|twats?|wank\w*)\b|\b[a-z]+\*{2,}\w*", re.I)       # the last: the speech model writes some as f***ing
BLEEP = 0.06                            # a bleep starts this much before the word, in seconds, and ends this much after
SMALL = titles.FILLER | set('no i the a yes you'.split())      # not worth stopping at when checking the whole video
LONG_LOOK = 2                           # the same as LOOK, for the long video
LONG_STYLE = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: Line,{font},SIZE65,{text},{outline},&H80000000,{bold},1,6,0,2,260,260,60
Style: Loud,{font},SIZE103,{shout},{outline},&H80000000,{bold},1,9,0,2,160,160,60

[Events]
Format: Layer, Start, End, Style, MarginV, Text
"""
STYLE = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: Word,{font},SIZE97,{text},{outline},&H80000000,{bold},1,8,0,2,120,180,{margin}
Style: Now,{font},SIZE97,{on},{word},{word},{bold},3,10,0,2,120,180,{margin}

[Events]
Format: Layer, Start, End, Style, MarginV, Text
"""


def read_audio(video):
    raw = quiet.run(['ffmpeg', '-v', 'error', '-i', str(video), '-vn', '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-'],
                         check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def loudness(audio):
    size = int(RATE * moments.STEP)
    blocks = audio[:len(audio) // size * size].reshape(-1, size)
    return 20 * np.log10(np.sqrt((blocks ** 2).mean(1)) + 1e-4)


def transcribe(audio, names, faster=False, say=print):
    model = str(downloads.speech(faster, say))
    say('Writing down what is said')
    folders = downloads.nvidia_folders()
    for d in folders:
        os.add_dll_directory(d)
        os.environ['PATH'] = d + ';' + os.environ['PATH']
    sys.modules.setdefault('av', types.ModuleType('av'))        # faster_whisper's own video reader. Not used, and not in the installer
    from faster_whisper import WhisperModel

    def hear(device, kind):
        found = WhisperModel(model, device=device, compute_type=kind).transcribe(
            audio, language='en', word_timestamps=True, vad_filter=True, condition_on_previous_text=False,
            hotwords=names or None)[0]
        return [dict(w=w.word, s=round(float(w.start), 2), e=round(float(w.end), 2), p=round(float(w.probability), 2)) for s in found for w in s.words]
    if not folders:        # trying the card without its library makes the next try hang, once the user has downloaded it
        return hear('cpu', 'int8')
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
def encoder(long=False):
    """The graphics card's encoder if it works here, else the processor's. A long video gets smaller files."""
    test = quiet.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=1080x1920:d=0.1', '-c:v', 'h264_nvenc', '-f', 'null', '-'],
                          stderr=subprocess.DEVNULL)
    return (['-c:v', 'h264_nvenc', '-preset', 'p5', '-cq', '28' if long else '22', '-b:v', '0'] if test.returncode == 0
            else ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '25' if long else '20'])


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


def menus(clip, words):
    """[[from, to]]: the long menu stretches of a clip, in seconds from its start. One starts after the word being said, and ends
    just as play starts, so that no menu shows. Both are on a fifth of a second, which is a whole number of frames in most videos.
    The card for the end of a raid is kept."""
    length = round(clip['e'] - clip['s'], 2)
    keep = [[a, b + REACTION] for a, b in clip['raid']]
    end = clip.get('ended')
    if keep and end and clip['s'] <= end['at'] < clip['e'] - 0.5:
        keep.append([end['at'] - clip['s'], end['at'] - clip['s'] + CARD_TIME])
    said = [(w['s'] - clip['s'], w['e'] - clip['s']) for w in words]
    out, at = [], 0
    for a, b in sorted(keep) + [[length, length]]:
        if a - at > LONG_MENU:
            word = max([e for s, e in said if s < at < e], default=0)
            out.append([math.ceil(word * 5 - 0.01) / 5 if word else math.floor(at * 5 + 0.01) / 5, math.ceil(a * 5 - 0.01) / 5 if a < length else length])
        at = max(at, b)
    return out if keep and length - sum(b - a for a, b in out) >= LEFT else []


def cuts(clip):
    """The menus to cut out, if this clip has that turned on."""
    return clip['menus'] if clip.get('cut') else []


def kept(clip, long):
    """[[from, to]]: what is left of the clip, which runs for long seconds with its tail."""
    edges = [0, *(t for a, b in cuts(clip) for t in (a, long if b >= clip['e'] - clip['s'] - 0.01 else b)), long]
    return [[a, b] for a, b in zip(edges[::2], edges[1::2]) if b > a]


def joined(clip, long):
    """(video filter, sound filter) that take the menus out. The picture is finished first, so all its times are the clip's own."""
    parts = kept(clip, long)
    if parts == [[0, long]]:
        return '', '[said]anull'
    gone = [[a[1], b[0]] for a, b in zip(parts, parts[1:])] + ([[0, parts[0][0]]] if parts[0][0] else [])
    show = '+'.join(f'gte(t,{a - 0.002:.3f})*lt(t,{b - 0.002:.3f})' for a, b in parts)
    late = '+'.join(f'gte(T,{b - 0.002:.3f})*{b - a:.3f}' for a, b in gone) or '0'
    n = len(parts)
    sound = f"[said]asplit={n}{''.join(f'[a{i}]' for i in range(n))};" + ''.join(
        f'[a{i}]atrim={a}:{b},asetpts=PTS-STARTPTS,afade=in:d=0.02,afade=out:st={b - a - 0.02:.3f}:d=0.02[s{i}];' for i, (a, b) in enumerate(parts))
    return f",select='{show}',setpts='PTS-({late})/TB'", sound + ''.join(f'[s{i}]' for i in range(n)) + f'concat=n={n}:v=0:a=1'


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


def shown(clip, text):
    """A caption as the subtitles file wants it."""
    return (mask(text) if clip['mask'] else text).replace('\\', '/').replace('{', '(').replace('}', ')')


def whole(folder, project):
    """The long video itself, as a clip: its subtitles and its length. They come from the transcript until the user edits them."""
    words, known = (json.loads((folder / f).read_text(encoding='utf-8')) for f in ('words.json', 'analysis.json'))
    return dict(dict(captions=moments.subtitles(words['words'], known['levels']), mask=True), **project.get('whole', {}), s=0, e=len(known['levels']) * moments.STEP,
                hints=unsure(words['words']))


def unsure(words, start=0, end=float('inf')):
    """The words from start to end that the speech model was not sure of, as screen.hints() gives them."""
    return [dict(at=round(w['s'] - start, 2), word=w['w'].strip(' .,?!'), seen=[]) for w in words
            if start <= w['s'] and w['e'] <= end and w.get('p', 1) < screen.UNSURE and titles.bare(w['w']) not in SMALL]


def whole_key(clip):
    return hashlib.sha1(json.dumps([clip['captions'], clip['mask'], LONG_LOOK]).encode()).hexdigest()


def bleeps(clip, words):
    """When a swear word is said, as the captions have it: [[from, to]] from the clip's start. web/shorts.html does the same."""
    out = []
    for a, b, text in clip['captions'] if clip['mask'] else []:
        if SWEARS.search(text):
            times = spoken((a, b, text), clip['s'], words) + [b]
            out += [[round(max(0, times[i] - BLEEP), 2), round(times[i + 1] + BLEEP, 2)] for i, w in enumerate(text.split()) if SWEARS.search(w)]
    return out


def bleeped(clip, words):
    """The filter that makes [said], the video's sound with a soft bleep in place of swearing."""
    when = '+'.join(f'between(t,{a},{b})' for a, b in bleeps(clip, words))
    if not when:
        return '[0:a:0]anull[said]'
    return (f"[0:a:0]aresample=48000,volume=0:enable='{when}'[clean];sine=f=1000:r=48000:d={clip['e'] - clip['s'] + 1:.2f},"
            f"volume=0:enable='not({when})'[bleep];[clean][bleep]amix=2:normalize=0:duration=first[said]")


def render_whole(video, clip, folder):
    """Make long.mp4, with the subtitles in the picture, and long.srt, to upload beside the original."""
    captions = [(a, b, shown(clip, text)) for a, b, text in clip['captions']]
    pop = '{\\fscx75\\fscy75\\t(0,80,\\fscx100\\fscy100)}'
    (folder / 'long.ass').write_text(styles.filled(LONG_STYLE, styles.load()) + ''.join(
        f"Dialogue: 0,{stamp(a)},{stamp(b)},{f'Loud,0,{pop}{t.upper()}' if '!' in t else f'Line,0,{pop}{t}'}\n" for a, b, t in captions), encoding='utf-8')
    clock = lambda t: '{:02}:{:02}:{:02},{:03}'.format(*(int(t) // x % y for x, y in ((3600, 100), (60, 60), (1, 60))), round(t % 1 * 1000) % 1000)
    (folder / 'long.srt').write_text('\n'.join(f'{i}\n{clock(a)} --> {clock(b)}\n{t}\n' for i, (a, b, t) in enumerate(captions, 1)), encoding='utf-8')
    words = json.loads((folder / 'words.json').read_text(encoding='utf-8'))['words']
    (folder / 'long.filter').write_text(f"[0:v:0]ass=long.ass:{styles.fonts()}[v];{bleeped(clip, words)};[said]{SOUND}[a]", encoding='utf-8')      # in a file, because it can be longer than a command may be
    p = quiet.start(['ffmpeg', '-v', 'error', '-progress', 'pipe:1', '-y', '-i', str(video), '-/filter_complex', 'long.filter', '-map', '[v]', '-map', '[a]',
                     *encoder(True), '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', 'long.new.mp4'],
                    cwd=folder, stdout=subprocess.PIPE, text=True)
    for line in p.stdout:
        if m := re.match(r'out_time_us=(\d+)', line):
            done = min(99, int(int(m[1]) / 1e4 / clip['e']))
            print(f'{done}%', flush=True)
            if bar := os.environ.get('RENDER_PROGRESS'):        # set by the script in render-queue.txt, for its own window
                Path(bar).write_text(f'{done} 100 percent', encoding='utf-8')
    if p.wait():
        raise RuntimeError('ffmpeg could not make the video')
    os.replace(folder / 'long.new.mp4', folder / 'long.mp4')


def render(video, clip, folder, n):
    """Make <n>.mp4 from the clip's own settings, so an edited clip renders the same way."""
    lines = []
    ending = card(clip)
    words = json.loads((folder / 'words.json').read_text(encoding='utf-8'))['words']
    for a, b, text in clip['captions']:
        text = shown(clip, text).upper()
        margin = CARD_MARGIN if ending and a < ending[1] + CARD_TIME and b > ending[1] else 0        # 0 is the style's own
        lines.append(f'Dialogue: 0,{stamp(a)},{stamp(b)},Word,{margin},{text}')
        said, times = text.split(), spoken((a, b, text), clip['s'], words) + [b]
        for i in range(len(said)):              # the same line again, with only the word being said showing
            line = ' '.join(f'{{\\alpha&H00&}}{w}{{\\alpha&HFF&}}' if i == j else w for j, w in enumerate(said))
            if stamp(times[i]) != stamp(times[i + 1]):
                lines.append(f'Dialogue: 1,{stamp(times[i])},{stamp(times[i + 1])},Now,{margin},{{\\alpha&HFF&}}{line}')
    (folder / f'{n}.ass').write_text(styles.filled(STYLE, styles.load(), margin=560 if clip['layout'] == 'fill' else 400) + '\n'.join(lines) + '\n', encoding='utf-8')
    more, stamp_on = stamped(clip, folder)
    long = clip['e'] - clip['s'] + 0.25
    cut, sound = joined(clip, round(long, 2))
    left = sum(b - a for a, b in kept(clip, round(long, 2)))
    sound += f',{SOUND},afade=in:d=0.05,afade=out:st={left - 0.15:.2f}:d=0.15[a]'        # no click at either end
    # Run inside the folder, so the captions path needs no escaping. Swap the new file in only once it is complete.
    quiet.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(clip['s']), '-t', f'{long:.2f}',
                    '-i', str(video), *SHADE, *more, '-filter_complex', f'{picture(clip)}{stamp_on},ass={n}.ass:{styles.fonts()}{cut}[v];{bleeped(clip, words)};{sound}', '-map', '[v]', '-map', '[a]',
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
    new = dict(clip, **pack.examine(video, s, e, clip['hud']), s=s, e=e,
               captions=sorted([round(a, 2), round(b, 2), t] for a, b, t in captions),
               hints=[dict(h, at=round(h['at'] + moved, 2)) for h in clip['hints']])
    return dict(new, menus=menus(new, words))


def load(folder):
    return json.loads((folder / 'clips.json').read_text(encoding='utf-8'))


def save(folder, project):
    (folder / 'clips.json').write_text(json.dumps(project, indent=1, ensure_ascii=False), encoding='utf-8')


def name(clip, words, pack):
    """A title for the clip, from what is said in it."""
    inside = [w for w in words if w['s'] >= clip['s'] - 0.01 and w['e'] <= clip['e'] + 0.01
              and not any(a <= w['s'] - clip['s'] < b for a, b in cuts(clip))]
    return mask(titles.title(inside, clip['why']['ending'], pack.telling, moments.usual(words)))


def whole_thumbnail(video, clip):
    return quiet.run(['ffmpeg', '-v', 'error', '-ss', f"{clip['e'] / 2:.2f}", '-i', str(video), '-vf', 'scale=320:-2', '-frames:v', '1', '-c:v', 'mjpeg',
                      '-q:v', '4', '-f', 'image2pipe', '-'], check=True, stdout=subprocess.PIPE).stdout


def thumbnail(video, clip):
    """A small JPEG of the finished clip's look, without captions, from the middle of its longest stretch of play."""
    a, b = max(clip['raid'], key=lambda r: r[1] - r[0], default=(0, clip['e'] - clip['s']))
    raid = [[0, clip['e'] - clip['s']]] if clip['raid'] else []         # ffmpeg counts from the moment it is asked for
    return quiet.run(['ffmpeg', '-v', 'error', '-ss', f"{clip['s'] + (a + b) / 2:.2f}", '-i', str(video), *SHADE, '-filter_complex',
                           picture(dict(clip, raid=raid)) + ',scale=216:-2[v]', '-map', '[v]', '-frames:v', '1', '-c:v', 'mjpeg',
                           '-q:v', '4', '-f', 'image2pipe', '-'], check=True, stdout=subprocess.PIPE).stdout


def key(clip):
    """Changes when anything that shows in the finished clip changes, except the caption style."""
    return hashlib.sha1(json.dumps([clip[k] for k in ('s', 'e', 'captions', 'layout', 'brighten', 'mask', 'raid', 'hud', 'lift')] + [card(clip), LOOK] + cuts(clip)).encode()).hexdigest()


def exports(folder):
    """{clip number: key of the clip as it was last exported}"""
    f = folder / 'exports.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


def export(folder, n):
    """Render one clip as it is now. 0 is the whole video."""
    project = load(folder)
    if n:
        clip = project['clips'][n - 1]
        render(project['video'], clip, folder, n)
    else:
        clip = whole(folder, project)
        render_whole(project['video'], clip, folder)
    (folder / 'exports.json').write_text(json.dumps({**exports(folder), str(n): key(clip) if n else whole_key(clip)}), encoding='utf-8')
    return made(folder, n)


def made(folder, n):
    return folder / (f'{n}.mp4' if n else 'long.mp4')


def analyse(video, folder, pack, say, faster=False):
    """Everything that needs the whole video. Done once, then kept in the folder."""
    own = NAMES.read_text(encoding='utf-8').strip() if NAMES.exists() else ''
    names = ', '.join(filter(None, (own, pack.listen)))
    saved, rest = folder / 'words.json', folder / 'analysis.json'
    heard = json.loads(saved.read_text(encoding='utf-8')) if saved.exists() else {}
    known = json.loads(rest.read_text(encoding='utf-8')) if rest.exists() else {}
    listen = (heard.get('names'), heard.get('faster', False)) != (names, faster)        # one of them changed, so listen again
    if listen or not known:
        say('Reading the sound')
        audio = read_audio(video)
    if listen:
        heard = dict(names=names, faster=faster, words=transcribe(audio, names, faster, say))
    heard.setdefault('raw', heard['words'])
    heard['words'] = fixes.in_words(heard['raw'], fixes.load())
    saved.write_text(json.dumps(heard), encoding='utf-8')
    if not known:
        known = dict(levels=[round(float(x), 1) for x in loudness(audio)], pages={})
    if known.get('pack') != pack.id:
        say('Looking for what happens')
        known.update(pack=pack.id, endings=pack.find(video))
        rest.write_text(json.dumps(known), encoding='utf-8')
    return heard['words'], known


def home(video, redo):
    """The video's folder, unless that would lose the user's edits."""
    folder = OUT / Path(video).stem[:60].strip(' .')
    if (folder / 'clips.json').exists() and not redo:
        raise ValueError(f'"{folder.name}" is done already. Starting over loses your edits to it.')
    return folder


def check(video):
    """ValueError if nothing can be made of this video."""
    found = json.loads(quiet.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height:stream_side_data=rotation', '-of', 'json', str(video)],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout or '{}').get('streams', [])
    pictures = [s for s in found if s.get('width')]
    if not pictures:
        raise ValueError(f'"{Path(video).name}" could not be read as a video.')
    if not any(s['codec_type'] == 'audio' for s in found):
        raise ValueError(f'"{Path(video).name}" has no sound, so there is nothing to write captions from.')
    wide, high = pictures[0]['width'], pictures[0]['height']
    if any(abs(x.get('rotation', 0)) == 90 for x in pictures[0].get('side_data_list', [])):       # filmed on a phone
        wide, high = high, wide
    if wide < high:
        raise ValueError(f'"{Path(video).name}" is upright already. Shorts are made from wide videos.')


def listen(video, redo, say, pack, faster):
    """What picking needs: the video, its folder, the pack, the words, the sentences and what else is known."""
    video = Path(video).resolve(strict=True)
    folder = home(video, redo)
    folder.mkdir(parents=True, exist_ok=True)
    pack = packs.load(pack)
    words, known = analyse(video, folder, pack, say, faster)
    return video, folder, pack, words, moments.sentences(words), known


def make(video, count=12, claude=False, redo=False, say=print, pack='any', faster=False, answer=''):
    """Pick the clips of one video, ready to look at in the app. Renders nothing. Returns the video's folder.

    answer is what the user's own Claude said to claude_pick.to_paste()."""
    video, folder, pack, words, sents, known = listen(video, redo, say, pack, faster)
    say('Picking moments')
    if answer:
        clips = claude_pick.pasted(sents, count, answer)
    elif claude:
        clips = claude_pick.pick(sents, count)
    else:
        clips = moments.pick(sents, moments.excitement(known['levels']), count, known['endings'], pack.exciting)
    with ThreadPoolExecutor(2) as pool:
        clips = list(pool.map(lambda c: finished(video, c, words, known, pack), clips))
    say('Checking unsure words against the screen')
    for c, h in zip(clips, screen.hints(video, words, clips, known['pages'])):
        c['hints'] = h
    (folder / 'analysis.json').write_text(json.dumps(known), encoding='utf-8')
    (folder / 'exports.json').unlink(missing_ok=True)       # the numbers now mean other clips
    save(folder, dict(video=str(video), pack=pack.id, clips=clips))
    return folder


def finished(video, clip, words, known, pack):
    """A clip with everything the page and the export need. Claude gives its own titles."""
    clip = dict(clip, **pack.examine(video, clip['s'], clip['e'], bool(known['endings'])), layout='auto', brighten=True, mask=True, card=True, cut=True,
                ended=moments.ended(clip['s'], clip['e'], known['endings']),
                captions=[[round(a, 2), round(b, 2), t] for a, b, t in moments.caption_groups(words, clip['s'], clip['e'])])
    clip['menus'] = menus(clip, words)
    return dict(dict(title=name(clip, words, pack)), **clip)


def own(folder, start, end):
    """A short of the part the user chose, in seconds of the video. It is not saved yet."""
    project = load(folder)
    words, known = (json.loads((folder / f).read_text(encoding='utf-8')) for f in ('words.json', 'analysis.json'))
    if not 3 <= end - start <= 180 or start < 0 or end > len(known['levels']) * moments.STEP:
        raise ValueError('A short must be 3 to 180 seconds long, and inside the video')
    words, endings = words['words'], known['endings']
    clip = dict(s=round(start, 2), e=round(end, 2), yours=True, why=dict(ending=moments.ending(start, end, endings), loud=0, keywords=[], talking=0),
                text=''.join(w['w'] for w in words if start <= w['s'] and w['e'] <= end).strip(), hints=unsure(words, start, end))
    return dict(finished(project['video'], clip, words, known, packs.load(project.get('pack', 'tarkov'))), cut=False)      # all of what they chose


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video', type=Path, help='a video, or with --export its folder in the data folder')
    p.add_argument('--pack', default='any', choices=packs.every(), help='what kind of video it is')
    p.add_argument('--count', type=int, default=12)
    p.add_argument('--claude', action='store_true', help='let Claude pick, from the transcript (needs an API key, billed)')
    p.add_argument('--faster', action='store_true', help='use a smaller speech model: quicker without an Nvidia card, more mistakes')
    p.add_argument('--redo', action='store_true', help='pick again, losing any edits')
    p.add_argument('--export', type=int, metavar='N', help='render clip N, or 0 for the whole video with subtitles')
    args = p.parse_args()
    if args.export is not None:
        print('made', export(args.video, args.export))
        return
    folder = make(args.video, args.count, args.claude, args.redo, pack=args.pack, faster=args.faster)
    for n, c in enumerate(load(folder)['clips'], 1):
        print(f"{n}. {stamp(c['s'])} to {stamp(c['e'])}  {c.get('title', '')} {c['why']}\n   {c['text'][:160]}")
    print('in', folder)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
