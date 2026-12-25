"""Check words Whisper was unsure of against the writing on screen at that moment: names, items, kill messages."""
import difflib, re, subprocess

import numpy as np

import quiet

UNSURE = 0.5            # Whisper's own confidence in a word, from 0 to 1
NEAR = 4                # seconds either side of the word to look at
ALIKE = 0.7
W, H = 1920, 1080


def plain(word):
    return re.sub(r'[^a-z]', '', word.lower())


def sound(word):
    """A rough spelling by sound, so that katsarella and Catzerela come out close."""
    w = plain(word)
    for a, b in (('ph', 'f'), ('ck', 'k'), ('c', 'k'), ('q', 'k'), ('z', 's'), ('x', 'ks'), ('y', 'i')):
        w = w.replace(a, b)
    return re.sub(r'(.)\1+', r'\1', w)


def best_match(word, seen):
    """The word on screen that is most like this one, or '' if none is close."""
    def alike(other):
        return difflib.SequenceMatcher(None, sound(word), sound(other)).ratio()
    options = [s for s in seen if len(plain(s)) >= 4 and abs(len(plain(s)) - len(plain(word))) <= 3]
    if len(plain(word)) < 4 or not options or any(plain(s) == plain(word) for s in options):
        return ''
    top = max(options, key=alike)
    return top if alike(top) >= ALIKE else ''


def players(seen):
    """Up to three player names: words with a capital in the middle, like CoolestJonas."""
    return [s for s in dict.fromkeys(seen) if re.search('[a-z][A-Z]', s)][:3]


def names_in(text):
    """The words in one line of screen text, with TTV and similar endings taken off names."""
    return [w for w in (re.sub(r'(?:_|TTV|TV|YT)+$', '', w) for w in re.findall(r"[A-Za-z][A-Za-z_']+", re.sub(r'(?<=TTV)_', ' ', text))) if len(w) >= 4]


def reader():
    from rapidocr import RapidOCR
    return RapidOCR(params={'Global.log_level': 'error'})


def read(engine, video, at):
    raw = quiet.run(['ffmpeg', '-v', 'error', '-ss', str(at), '-i', str(video), '-frames:v', '1', '-vf', f'scale={W}:{H}',
                          '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], check=True, stdout=subprocess.PIPE).stdout
    if len(raw) != W * H * 3:
        return []
    found = engine(np.frombuffer(raw, np.uint8).reshape(H, W, 3))
    return [w for text, sure in zip(found.txts or (), found.scores or ()) if sure > 0.7 for w in names_in(text)]


def hints(video, words, clips, pages):
    """pages: {second: words on screen}, filled in here so that the next pick is quicker.

    For each clip, the unsure words in it: [{at, word, seen}].

    seen lists what it may be: a word on screen that sounds alike or, for an unknown name, the player names on screen."""
    engine = reader()
    out = []
    for c in clips:
        found = []
        for before, w in zip([dict(w='.')] + words, words):
            if w['p'] < UNSURE and c['s'] <= w['s'] and w['e'] <= c['e'] and len(plain(w['w'])) >= 4:
                seen = []
                for t in range(max(0, int(w['s']) - NEAR) // 2 * 2, int(w['e']) + NEAR + 1, 2):
                    if str(t) not in pages:
                        pages[str(t)] = read(engine, video, t)
                    seen += pages[str(t)]
                match = best_match(w['w'], seen)
                is_name = w['w'].strip()[:1].isupper() and before['w'].strip()[-1:] not in '.?!'     # not just a new sentence
                found.append(dict(at=round(w['s'] - c['s'], 2), word=w['w'].strip(' .,?!'),
                                  seen=[match] if match else players(seen) if is_name else []))
        out.append(found)
    return out
