"""Pick the moments worth clipping, from the words said and how loud the video is. No video or model needed here."""
import re

import numpy as np

STEP = 0.5          # seconds covered by each loudness value
SHORTEST, LONGEST = 20, 60
PAUSE = 0.8         # a silence this long ends a sentence, even without a full stop
LEADS = set("""a an the to of in on at for with from by and but or so if that than as my your his her our their its this is are was were be
i i'm you we they he she it's there's i've don't can't not no very really just how why what who when because""".split())       # a caption should not end on these
SHOUT = 1.4         # this far above the video's usual level, a caption is a shout
KEYWORDS = set('''omg god wow holy insane crazy clutch dead died kill killed shot run help no what how
wait lets yes finally won win lost please scared laugh funny'''.split())


def sentences(words):
    """Group [{w, s, e}] into [{s, e, text}], ending at . ? ! or a pause."""
    out, group = [], []
    for i, word in enumerate(words):
        group.append(word)
        last = i == len(words) - 1
        if last or re.search(r'[.?!]["\']?$', word['w'].strip()) or words[i + 1]['s'] - word['e'] > PAUSE:
            out.append(dict(s=group[0]['s'], e=group[-1]['e'], text=''.join(w['w'] for w in group).strip()))
            group = []
    return out


def excitement(levels):
    """Loudness in dB per STEP -> how far each is above this video's usual level."""
    levels = np.asarray(levels, float)
    return np.clip((levels - np.median(levels)) / (levels.std() or 1), -2, 4)


def ended(start, end, endings):
    """The death or extraction this clip builds up to, or None. The end screen shows a few seconds after the moment."""
    return next((x for x in endings if start <= x['at'] - 12 and x['at'] - 2 <= end), None)


def ending(start, end, endings):
    return (ended(start, end, endings) or {}).get('kind', '')


def score(sents, excite, endings=(), exciting=frozenset()):
    """(score, reasons) of a clip made of these sentences."""
    start, end = sents[0]['s'], sents[-1]['e']
    window = np.sort(excite[int(start / STEP):int(end / STEP) + 1])
    loud = float(window[-max(1, len(window) // 5):].mean())
    said = re.findall(r"[a-z']+", ' '.join(s['text'] for s in sents).lower())
    hits = [w for w in dict.fromkeys(said) if w.replace("'", '') in KEYWORDS | exciting]
    talking = sum(s['e'] - s['s'] for s in sents) / (end - start)
    kind = ending(start, end, endings)
    return (loud + 0.25 * min(len(hits), 6) + talking + (1.5 if kind else 0),
            dict(ending=kind, loud=round(loud, 2), keywords=hits, talking=round(talking, 2)))


def apart(a, others):
    return all(a['e'] <= c['s'] or a['s'] >= c['e'] for c in others)


def pick(sents, excite, count, endings=(), exciting=frozenset(), taken=()):
    """The best `count` clips that do not overlap each other or those taken, best first. Each starts and ends on a sentence."""
    options = []
    for i in range(len(sents)):
        for j in range(i, len(sents)):
            length = sents[j]['e'] - sents[i]['s']
            if length > LONGEST:
                break
            if length >= SHORTEST:
                points, why = score(sents[i:j + 1], excite, endings, exciting)
                options.append(dict(s=sents[i]['s'], e=sents[j]['e'], score=round(points, 2), why=why,
                                    text=' '.join(s['text'] for s in sents[i:j + 1])))
    chosen = []
    for o in sorted(options, key=lambda o: -o['score']):
        if len(chosen) < count and apart(o, chosen) and apart(o, taken):
            chosen.append(o)
    return chosen


def subtitles(words, levels):
    """Captions for the whole video: [[from, to, text]], a few words at a time. Shouted ones end in !, which draws them big."""
    groups, excite, out = caption_groups(words, 0, float('inf'), most=4), excitement(levels), []
    stops = {w['e'] for w in words if re.search(r'[.,?!]$', w['w'].strip())}
    for i, (a, b, text) in enumerate(groups):
        after = groups[i + 1][0] if i + 1 < len(groups) else b + 1
        loud = excite[int(a / STEP):int(b / STEP) + 1].max(initial=0) >= SHOUT
        ends = b in stops or after - b > 0.4 or i + 1 < len(groups) and groups[i + 1][2][0].isupper()       # not in the middle of a sentence
        out.append([round(a, 2), round(after if after - b < 0.4 else b + 0.2, 2), text + '!' if loud and ends and text[-1] not in '!?' else text])        # no flicker between two
    return out


def plain(text):
    """Without full stops and commas, which captions do not show. Those inside a number stay: 10,000."""
    return re.sub(r'[.,…]+(?=\s|$)', '', text).strip()


def usual(words):
    """The words that are somewhere in lower case, so that a capital on one starts a sentence."""
    return {w for w in (x['w'].strip().strip('.,?!') for x in words) if w.islower()}


def opens(word, common):
    """Does this word start a sentence, going by its capital? "I" always has one."""
    return bool(re.match(r"[A-Z](?<!I\b)", word.strip())) and word.lower().strip().strip('.,?!') in common


def caption_groups(words, start, end, most=3):
    """Words inside the clip, a few at a time: [(from, to, text)] in seconds from the clip's start."""
    inside = [w for w in words if w['s'] >= start - 0.01 and w['e'] <= end + 0.01]
    said = [w['w'].strip() for w in inside]
    common = usual(inside)
    groups, first = [], 0
    for i, w in enumerate(inside):
        if (i == len(inside) - 1 or re.search(r'[.?!]["\']?$', said[i]) or inside[i + 1]['s'] - w['e'] > 0.4
                or opens(said[i + 1], common)):
            for a, b in split(said[first:i + 1], most):
                if text := plain(''.join(x['w'] for x in inside[first + a:first + b])):
                    groups.append((inside[first + a]['s'] - start, inside[first + b - 1]['e'] - start, text))
            first = i + 1
    return groups


def split(phrase, most):
    """Where to cut a phrase into captions: [(from, to)]. Best after a comma, and not after a word that leads on, or with one word alone."""
    best = [(0, [])]
    for b in range(1, len(phrase) + 1):
        options = []
        for a in range(max(0, b - most), b):
            commas = sum(w.endswith(',') for w in phrase[a:b - 1])
            leads = b < len(phrase) and phrase[b - 1].lower() in LEADS
            options.append((best[a][0] + 1 + 1.5 * commas + 1.5 * leads + 2 * (b - a == 1) - phrase[b - 1].endswith(','), best[a][1] + [(a, b)]))
        best.append(min(options))
    return best[-1][1]
