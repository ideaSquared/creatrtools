"""Write the subtitles of a video, as an .srt file beside it. Everything runs on this computer."""
import json, os, re, subprocess, sys, tempfile, types
from pathlib import Path

import numpy as np

import downloads
import paths
import quiet

NAMES = paths.DATA / 'names.txt'         # optional: names it should listen for, in every video
RATE = 16000
PART, LATE = 600, 30        # a video is listened to in parts of about this many seconds, and one ends in its last LATE
STEP = 0.5                  # seconds covered by each loudness value
MOST = 4                    # words in a subtitle
PAUSE = 0.4                 # a silence this long ends a subtitle, in seconds. After a shorter one it stays up until the next, so nothing flickers
LEAST = 0.3                 # how long a subtitle stays up at least, in seconds. The next one waits for it
LEADS = set("""a an the to of in on at for with from by and but or so if that than as my your his her our their its this is are was were be
i i'm you we they he she it's there's i've don't can't not no very really just how why what who when because""".split())       # a subtitle should not end on these
SWEARS = re.compile(r"\b(?:(?:mother)?fuck\w*|(?:bull)?shit\w*|bitch\w*|cunts?|dick(?:s|head\w*)?|cock(?:s|sucker\w*)?|pussy|pussies|"
                    r"assholes?|bastards?|twats?|wank\w*)\b", re.I)


def check(video):
    """How long the video is, in seconds, or ValueError if there is nothing to listen to or no way to save beside it."""
    video = Path(video)
    if not video.is_file():
        raise ValueError(f'There is no file {video}')
    said = quiet.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type:format=duration', '-of', 'json', str(video)],
                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    found = json.loads(said or '{}')
    if not found.get('streams'):
        raise ValueError(f'"{video.name}" could not be read as a video.')
    if not any(s['codec_type'] == 'audio' for s in found['streams']):
        raise ValueError(f'"{video.name}" has no sound, so there is nothing to subtitle.')
    try:
        tempfile.TemporaryFile(dir=video.parent).close()
    except OSError:
        raise ValueError(f'Nothing can be saved in {video.parent}. Copy the video to another folder first.')
    return float(found['format'].get('duration', 0))


def read_audio(video, at, length):
    # first_pts: sound that starts later than the picture keeps its place
    raw = quiet.run(['ffmpeg', '-v', 'error', '-ss', str(at), '-t', str(length), '-i', str(video), '-vn', '-af', 'aresample=async=1:first_pts=0',
                     '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-'], check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def pause(audio):
    """How much of this part to use, in samples: up to the quietest place near its end, so that no word is cut in two."""
    size = int(RATE * STEP)
    blocks = audio[:len(audio) // size * size].reshape(-1, size)
    levels = (blocks ** 2).mean(1)[-int(LATE / STEP):]
    quietest = int(np.argmin(np.maximum(levels[:-1], levels[1:])))
    return (len(blocks) - len(levels) + quietest + 1) * size


def listener(names, faster=False, say=print):
    """A function that writes down what is said in some sound: [{w, s, e}]. It tells far(seconds) how far it is."""
    model = str(downloads.speech(faster, say))
    folders = downloads.nvidia_folders()
    for d in folders:
        os.add_dll_directory(d)
        os.environ['PATH'] = d + ';' + os.environ['PATH']
    sys.modules.setdefault('av', types.ModuleType('av'))        # faster_whisper's own video reader. Not used, and not in the installer
    from faster_whisper import WhisperModel
    ways = [('cuda', 'int8_float16')] * bool(folders) + [('cpu', 'int8')]        # trying the card without its library makes the next try hang, once the user has downloaded it
    loaded = []

    def hear(audio, far=lambda seconds: None):
        out = []
        try:
            if not loaded:
                loaded.append(WhisperModel(model, device=ways[0][0], compute_type=ways[0][1]))
            for part in loaded[0].transcribe(audio, language='en', word_timestamps=True, vad_filter=True, condition_on_previous_text=False, hotwords=names or None)[0]:
                out += [dict(w=w.word, s=float(w.start), e=float(w.end)) for w in part.words]
                far(part.end)
            return out
        except (RuntimeError, ValueError) as e:
            if len(ways) == 1:
                raise
            print('no GPU, using the processor (slower):', e)
            ways.pop(0)
            loaded.clear()
            return hear(audio, far)
    return hear


def transcript(video, length, faster, say):
    names = NAMES.read_text(encoding='utf-8').strip() if NAMES.exists() else ''
    hear, words, at, last = listener(names, faster, say), [], 0, False
    while not last:
        far = lambda seconds: say(f'Listening, {min(99, int((at + seconds) * 100 / length))}%' if length else 'Listening')
        far(0)
        audio = read_audio(video, at, PART)
        last = len(audio) < (PART - 1) * RATE
        if not last:
            audio = audio[:pause(audio)]
        if len(audio) >= RATE:
            words += [dict(w, s=w['s'] + at, e=w['e'] + at) for w in hear(audio, far)]
        at += len(audio) / RATE
    return words


def plain(text):
    """Without full stops and commas, which subtitles do not show. Those inside a number stay: 10,000."""
    return re.sub(r'[.,…]+(?=\s|$)', '', text).strip()


def split(phrase):
    """Where to cut a phrase into subtitles: [(from, to)]. Best after a comma, and not after a word that leads on, or with one word alone."""
    best = [(0, [])]
    for b in range(1, len(phrase) + 1):
        options = []
        for a in range(max(0, b - MOST), b):
            commas = sum(w.endswith(',') for w in phrase[a:b - 1])
            leads = b < len(phrase) and phrase[b - 1].lower() in LEADS
            options.append((best[a][0] + 1 + 1.5 * commas + 1.5 * leads + 2 * (b - a == 1) - phrase[b - 1].endswith(','), best[a][1] + [(a, b)]))
        best.append(min(options))
    return best[-1][1]


def lines(words):
    """The subtitles, a few words at a time: [(from, to, text)]."""
    said = [w['w'].strip() for w in words]
    common = {w for w in (x.strip('.,?!') for x in said) if w.islower()}         # a capital on one of these starts a sentence. On another word it is a name
    opens = lambda word: re.match(r'[A-Z](?<!I\b)', word) and word.lower().strip('.,?!') in common
    groups, first = [], 0
    for i, w in enumerate(words):
        if i == len(words) - 1 or re.search(r'[.?!]["\']?$', said[i]) or words[i + 1]['s'] - w['e'] > PAUSE or opens(said[i + 1]):
            for a, b in split(said[first:i + 1]):
                if text := plain(''.join(x['w'] for x in words[first + a:first + b])):
                    groups.append((words[first + a]['s'], words[first + b - 1]['e'], text))
            first = i + 1
    after = [g[0] for g in groups[1:]] + [float('inf')]
    out, free = [], 0
    for (a, b, text), then in zip(groups, after):
        a = max(a, free)
        free = max(a + LEAST, then if then - b < PAUSE else b + 0.2)
        out.append((a, free, text))
    return out


def mask(text):
    """fucking -> f*****g"""
    return SWEARS.sub(lambda m: m[0][0] + '*' * (len(m[0]) - 2) + m[0][-1], text)


def srt(subtitles):
    clock = lambda t: '{:02}:{:02}:{:02},{:03}'.format(t // 3600000, t // 60000 % 60, t // 1000 % 60, t % 1000)
    return '\n'.join(f'{i}\n{clock(round(a * 1000))} --> {clock(round(b * 1000))}\n{text}\n' for i, (a, b, text) in enumerate(subtitles, 1))


def save(video, text):
    """Put it beside the video, under the video's name. A file that is there already is never replaced."""
    for n in range(1, 1000):
        to = video.with_name(video.stem + (f' ({n})' if n > 1 else '') + '.srt')
        try:
            with to.open('x', encoding='utf-8', newline='\r\n') as f:        # on a Mac too: Resolve is said to need it
                f.write(text)
            return to
        except FileExistsError:
            pass
    raise ValueError('There are too many subtitle files beside this video')


def make(video, faster=False, hide=True, say=print):
    """Write the .srt, and return where it is. hide: put stars in swear words."""
    video = Path(video)
    subtitles = lines(transcript(video, check(video), faster, say))
    if not subtitles:
        raise ValueError('Nobody was heard talking in this video')
    return save(video, srt([(a, b, mask(text) if hide else text) for a, b, text in subtitles]))
