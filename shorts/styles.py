"""How the captions look: the creator's one style, for every video and short. Changing it leaves what is exported already as it is."""
import json, re

import paths

FOLDER = paths.ROOT / 'web/captions'        # the page draws with the same files. Only fonts whose licence allows commercial use and shipping them
# line: the height of a line, and low: how much of it is below the letters, both from the font file. much: evens out how big the fonts look
FONTS = dict(
    barlow=dict(name='Barlow', family='Barlow Semi Condensed', file='BarlowSemiCondensed-Bold.ttf', bold=-1, line=1.35, low=0.1933, much=1),
    poppins=dict(name='Poppins', family='Poppins ExtraBold', file='Poppins-ExtraBold.ttf', bold=0, line=1.762, low=0.3558, much=0.85),
    bebas=dict(name='Bebas Neue', family='Bebas Neue', file='BebasNeue-Regular.ttf', bold=0, line=1.3, low=0.2692, much=1.2),
    anton=dict(name='Anton', family='Anton', file='Anton-Regular.ttf', bold=0, line=1.7334, low=0.1899, much=0.95),
    bangers=dict(name='Bangers', family='Bangers', file='Bangers-Regular.ttf', bold=0, line=1.757, low=0.2026, much=1.1),
    luckiest=dict(name='Luckiest Guy', family='Luckiest Guy', file='LuckiestGuy-Regular.ttf', bold=0, line=1.2256, low=0.2008, much=0.9))
SIZES = (0.85, 1, 1.15)
DEFAULT = dict(font='barlow', size=1, text='#eceee8', outline='#060807', word='#7aa100', shout='#ffd83c')     # word: behind the one being said in a short. shout: in the whole video


def load():
    f = paths.DATA / 'style.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else DEFAULT


def save(style):
    paths.DATA.mkdir(parents=True, exist_ok=True)         # it can be chosen before anything else is made
    (paths.DATA / 'style.json').write_text(json.dumps(style), encoding='utf-8')


def checked(data):
    """The style as sent by the page, or ValueError."""
    style = {k: data[k] for k in DEFAULT}
    if style['font'] not in FONTS or style['size'] not in SIZES or not all(re.fullmatch('#[0-9a-f]{6}', str(style[k])) for k in ('text', 'outline', 'word', 'shout')):
        raise ValueError('Unknown caption style')
    return style


def colour(hex):
    """#rrggbb as a subtitles file has it: blue first."""
    return f'&H00{hex[5:7]}{hex[3:5]}{hex[1:3]}'.upper()


def on(hex):
    """Dark or light letters, whichever can be read on this colour. web/shorts.html does the same."""
    r, g, b = (int(hex[i:i + 2], 16) for i in (1, 3, 5))
    return '#0c0e08' if r * 0.299 + g * 0.587 + b * 0.114 > 120 else '#ffffff'


def filled(template, style, **more):
    """The top of a subtitles file, from the user's style. A size in it is of the letters, in pixels, before evening out."""
    font = FONTS[style['font']]
    size = lambda m: f"{int(m[1]) * font['much'] * font['line'] * style['size']:.1f}"
    values = dict({k: colour(style[k]) for k in ('text', 'outline', 'word', 'shout')}, on=colour(on(style['word'])), font=font['family'], bold=font['bold'], **more)
    return re.sub(r'SIZE(\d+)', size, template.format(**values))


def fonts():
    """The option that shows ffmpeg the fonts, escaped once for the filter and once for the list of filters."""
    path = re.sub(r"([\\':])", r'\\\1', FOLDER.as_posix())
    return 'fontsdir=' + re.sub(r"([\\'\[\],;])", r'\\\1', path)
