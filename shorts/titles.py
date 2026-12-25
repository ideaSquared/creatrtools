"""Name a clip after the best line said in it. A suggestion to edit: it is chosen by rules, not understanding."""
import re

from shorts import moments

STORY = {4: 'killed died dead won clutch',
         3: 'kill die scared shoot shot fight insane crazy banned stupid mad pissed trust push',
         2: 'boss never literally worst best need how why lost six two million first hard'}
WORTH = {w: points for points, words in STORY.items() for w in words.split()}
FILLER = set('oh uh um like bro okay ok yeah yo so and but or because guys well my god gosh please just actually then that l w wait now though'.split())
WEAK_END = set('a an the to of in on at for and or but with my your his their is are was were if i you he they it that this like so because gonna have had do did'.split())
START = set('i i\'m im why how what who they he she this no my never we you there is are do can will'.split())
LONGEST = 52


def bare(word):
    return re.sub(r"[^a-z']", '', word.lower())


def best_line(words, telling, common):
    """The 4 to 10 words in a row that tell the most, from [{w, s, e}]."""
    worth = {**WORTH, **telling}
    best, line = 0, ''
    for i in range(len(words)):
        opens = i == 0 or re.search(r'[.?!,]$', words[i - 1]['w'].strip()) or words[i]['s'] - words[i - 1]['e'] > 0.3 or moments.opens(words[i]['w'], common)
        first = bare(words[i]['w'])
        if first in FILLER or not (opens or first in ('i', "i'm", 'why', 'how')):
            continue
        for j in range(i + 3, min(i + 10, len(words))):
            if re.search(r'[.?!]$', words[j - 1]['w'].strip()) or words[j]['s'] - words[j - 1]['e'] > 0.8 or moments.opens(words[j]['w'], common):
                break                                           # the sentence is over
            said = [bare(w['w']) for w in words[i:j + 1]]
            text = ''.join(w['w'] for w in words[i:j + 1]).strip()
            if said[-1] in WEAK_END or said[-1] in FILLER or len(text) > LONGEST:
                continue
            closes = j == len(words) - 1 or re.search(r'[.?!,]$', words[j]['w'].strip()) or words[j + 1]['s'] - words[j]['e'] > 0.3 or moments.opens(words[j + 1]['w'], common)
            points = (sum(worth.get(w, 0) for w in set(said)) - 2 * sum(w in FILLER for w in said) - (len(said) - len(set(said)))
                      + (3 if closes else 0) + (2 if opens else 0) + (1.5 if first in START else 0) - 2 * text.count(',')
                      - 3 * sum(w.get('p', 1) < 0.5 for w in words[i:j + 1]))
            if points > best:
                best, line = points, text
    return line.strip(' ,.')


def title(words, ending='', telling={}, common=()):
    """words: those inside the clip. common: moments.usual() of the whole video. ending: death, extraction or ''. telling: {word: points}, from the pack."""
    line = best_line(words, telling, common)
    line = line[:1].upper() + line[1:]
    line = re.sub(r"\bi(?='|\b)", 'I', line)
    label = dict(death='Died', extraction='Extracted').get(ending, '')
    return f'{label}: {line}' if label and line else line or label or 'Untitled'
