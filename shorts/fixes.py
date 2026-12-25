"""Words the speech model keeps getting wrong, and what the user says they are. Those to remember are kept for later videos."""
import json

import paths

FILE = paths.DATA / 'fixes.json'        # {wrong: right}
EDGES = '.,?!…"'


def bare(word):
    return word.strip().strip(EDGES).lower()


def load():
    return json.loads(FILE.read_text(encoding='utf-8')) if FILE.exists() else {}


def remember(wrong, right=''):
    """Keep a fix, or forget it when right is empty."""
    kept = {w: r for w, r in load().items() if w.lower() != wrong.lower()}
    if right:
        kept[wrong] = right
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding='utf-8')


def checked(wrong, right):
    """Both as they are kept, or ValueError. web/shorts.html offers the same."""
    wrong, right = ' '.join(w.strip(EDGES) for w in str(wrong).split()), ' '.join(str(right).split())
    if not wrong or not right or len(wrong.split()) > 3 or len(right) > 60:
        raise ValueError('A fix is one to three words, and what they should be')
    return wrong, right


def found(said, fixes):
    """Where said, a list of words, has something to fix: [(from, to, the words to put there)]."""
    out, i, order = [], 0, sorted(fixes.items(), key=lambda f: -len(f[0].split()))
    heard = [bare(w) for w in said]
    while i < len(said):
        for wrong, right in order:
            n = len(wrong.split())
            if heard[i:i + n] == wrong.lower().split():
                if said[i].strip()[0].isupper() and wrong[0].islower():        # it starts a sentence
                    right = right[0].upper() + right[1:]
                last = said[i + n - 1].strip()
                out.append((i, i + n, (right.rstrip(EDGES) + last[len(last.rstrip(EDGES)):]).split()))
                i += n
                break
        else:
            i += 1
    return out


def in_text(text, fixes):
    said = text.split()
    for a, b, new in reversed(found(said, fixes)):
        said[a:b] = new
    return ' '.join(said)


def in_words(words, fixes):
    """The transcript with the fixes in it. More or fewer words than before share out the time."""
    words = list(words)
    for a, b, new in reversed(found([w['w'] for w in words], fixes)):
        old, s, each = words[a:b], words[a]['s'], (words[b - 1]['e'] - words[a]['s']) / len(new)
        times = [(w['s'], w['e']) for w in old] if len(old) == len(new) else [(round(s + i * each, 2), round(s + (i + 1) * each, 2)) for i in range(len(new))]
        words[a:b] = [dict(w=' ' + w, s=x, e=y, p=1) for w, (x, y) in zip(new, times)]
    return words
