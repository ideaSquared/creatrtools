"""Pick the moments worth clipping, from the words said and how loud the video is. No video or model needed here."""
import re

import numpy as np

STEP = 0.5          # seconds covered by each loudness value
SHORTEST, LONGEST = 20, 60
PAUSE = 0.8         # a silence this long ends a sentence, even without a full stop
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


def pick(sents, excite, count, endings=(), exciting=frozenset()):
    """The best `count` clips that do not overlap, best first. Each starts and ends on a sentence."""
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
        if len(chosen) < count and all(o['e'] <= c['s'] or o['s'] >= c['e'] for c in chosen):
            chosen.append(o)
    return chosen


def plain(text):
    """Without full stops and commas, which captions do not show. Those inside a number stay: 10,000."""
    return re.sub(r'[.,…]+(?=\s|$)', '', text).strip()


def caption_groups(words, start, end, most=3):
    """Words inside the clip, a few at a time: [(from, to, text)] in seconds from the clip's start."""
    inside = [w for w in words if w['s'] >= start - 0.01 and w['e'] <= end + 0.01]
    groups, group = [], []
    for i, w in enumerate(inside):
        group.append(w)
        if (i == len(inside) - 1 or len(group) == most or re.search(r'[.?!,]$', w['w'].strip())
                or inside[i + 1]['s'] - w['e'] > 0.4):
            if text := plain(''.join(x['w'] for x in group)):
                groups.append((group[0]['s'] - start, group[-1]['e'] - start, text))
            group = []
    return groups
