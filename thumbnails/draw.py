"""Draw a design. The live preview and the finished thumbnail both come from here, so they always match.

A design is on a 1920x1080 page, whatever size it is drawn at:
    versus: two sides instead of one
    sides:  [{picture, zoom, x, y, blur, colour}]     a picture for each side; x and y (0 to 1) say which part of it shows
    items:  [{type, x, y, size, turn, ...}], bottom first
        photo  photo, wear, ears, head      size is the gap between the eyes or, with no eyes marked, the width
        text   say, colour
        tag    say, colour
        arrow  colour, bend                 size is the length
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import paths

HERE = Path(__file__).parent
PHOTOS = paths.DATA / 'photos'
W, H = 1920, 1080
TOP, BOTTOM = .55, .45                  # where the line between two sides starts and ends
CLEAR = (0, 0, 0, 0)
INK = (12, 12, 14)
# Where a prop goes, in eye gaps from the point between the eyes: width, right, down, turn, in front of the face?
PROPS = {'vest': (5.2, 0, 2.85, 0, False), 'rifle': (5.4, .15, 3.35, 24, True), 'helmet': (3.75, 0, -.92, 0, True)}
EARS = 1.02                             # what is higher than this above the eyes is ears, which poke out through a helmet


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def font(size):
    return ImageFont.truetype(str(HERE / 'fonts/Anton-Regular.ttf'), max(6, round(size)))


def shade(alpha, blur, strength, inside=None):
    """A soft black shadow of a shape."""
    a = np.asarray(alpha.filter(ImageFilter.GaussianBlur(blur)), np.float32) * strength
    if inside is not None:
        a = a * np.asarray(inside, np.float32) / 255
    out = Image.new('RGBA', alpha.size, (0, 0, 0, 255)); out.putalpha(Image.fromarray(a.astype('uint8')))
    return out


# ---- the things that can be put on the page. Each gives (picture, the point in it that x and y are)

def furry(area, gap):
    """Round off a rough outline and fray it into short strands, so that it looks like fur and not like scissors."""
    size = gap * .06; l, t, r, b = area.getbbox(); y, x = np.mgrid[0:area.height, 0:area.width]
    angle = (np.arctan2(y - (t + b) / 2, x - (l + r) / 2) / (2 * np.pi) + .5) * 1499
    strand = np.convolve(np.random.default_rng(1).random(1500), [.25, .5, .25], 'same')[angle.astype(int)] - .5
    a = np.asarray(area.filter(ImageFilter.GaussianBlur(size * 1.6)), np.float32) / 255
    return np.asarray(Image.fromarray((np.clip((a - .5 + strand * .7) * 3 + .5, 0, 1) * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(size * .14)), np.float32) / 255


def head(size, mid, gap, scale):
    """The outline of a head and its ears round the eyes."""
    g = gap * scale; area = Image.new('L', size); d = ImageDraw.Draw(area); x, y = mid
    d.ellipse((x - 1.4 * g, y - 1.05 * g, x + 1.4 * g, y + 1.56 * g), fill=255)
    d.polygon([(x - 1.4 * g, y), (x - 1.3 * g, y - 2.3 * g), (x + 1.3 * g, y - 2.3 * g), (x + 1.4 * g, y)], fill=255)
    return furry(area, gap)


@lru_cache(8)
def cut_out(photo, changed):
    i = Image.open(PHOTOS / f'{photo}.png'); i.load()
    i.putalpha(i.getchannel('A').filter(ImageFilter.MinFilter(3)))      # a hair smaller, to lose the edge of the old background
    return i


def eyes_of(photo):
    f = PHOTOS / f'{photo}.json'
    return json.loads(f.read_text(encoding='utf-8'))['eyes'] if f.exists() else None


@lru_cache(24)
def dressed(photo, changed, eyes, size, wear, ears, head_only):
    """A photo with its props on, `size` pixels between the eyes. eyes and wear are tuples, so that it can be remembered."""
    cut = cut_out(photo, changed)
    if not eyes:
        cut = cut.crop(cut.getchannel('A').point(lambda v: 255 * (v > 40)).getbbox()); cut = cut.resize((size, max(1, size * cut.height // cut.width)), Image.LANCZOS)
        return cut, (cut.width / 2, cut.height / 2)
    ax, ay, bx, by = eyes; k = size / max(1, np.hypot(bx - ax, by - ay)); gap = size
    cut = cut.resize((max(1, round(cut.width * k)), max(1, round(cut.height * k))), Image.LANCZOS); eye = ((ax + bx) / 2 * k, (ay + by) / 2 * k)
    cut = cut.rotate(np.degrees(np.arctan2(by - ay, bx - ax)), Image.BICUBIC, center=eye)       # level
    mid = (int(max(4.2 * gap, eye[0] + 1)), int(max(3 * gap, eye[1] + 1)))
    page = (int(mid[0] + max(4.2 * gap, cut.width - eye[0])) + 2, int(mid[1] + max(6.5 * gap, cut.height - eye[1])) + 2)
    out, face = Image.new('RGBA', page, CLEAR), Image.new('RGBA', page, CLEAR); face.paste(cut, (round(mid[0] - eye[0]), round(mid[1] - eye[1])))
    if head_only:
        face.putalpha(Image.fromarray((np.asarray(face.getchannel('A'), np.float32) * head(page, mid, gap, head_only)).astype('uint8')))

    above = np.clip((mid[1] - EARS * gap - np.arange(page[1])[:, None]) / (gap * .10) + .5, 0, 1)
    if 'helmet' in wear and not ears:           # nothing may stick out of it
        face.putalpha(Image.fromarray((np.asarray(face.getchannel('A')) * (1 - above)).astype('uint8')))

    def put_on(prop):
        width, right, down, turn, _ = PROPS[prop]
        i = Image.open(HERE / 'props' / f'{prop}.png'); i = i.resize((int(width * gap), int(width * gap * i.height / i.width)), Image.LANCZOS).rotate(turn, Image.BICUBIC, expand=True)
        layer = Image.new('RGBA', page, CLEAR); layer.paste(i, (int(mid[0] + right * gap - i.width / 2), int(mid[1] + down * gap - i.height / 2)))
        out.alpha_composite(shade(layer.getchannel('A'), gap * .09, .75, out.getchannel('A'))); out.alpha_composite(layer)

    for prop in wear:
        if not PROPS[prop][4]: put_on(prop)
    if wear: out.alpha_composite(shade(face.getchannel('A'), gap * .16, .8, out.getchannel('A')))
    out.alpha_composite(face)
    for prop in wear:
        if PROPS[prop][4]: put_on(prop)
    if 'helmet' in wear and ears:
        tips = face.copy()
        tips.putalpha(Image.fromarray((np.asarray(face.getchannel('A')) * above).astype('uint8')))
        out.alpha_composite(shade(tips.getchannel('A'), gap * .07, .7, out.getchannel('A'))); out.alpha_composite(tips)
    return out, mid


def photo(item, k, scene):
    """The photo in an item, lit for its scene: the arguments of background()."""
    f = PHOTOS / f"{item['photo']}.png"; eyes = eyes_of(item['photo'])
    return lit((item['photo'], f.stat().st_mtime, eyes and (*eyes[0], *eyes[1]), max(4, round(item['size'] * k)),
                tuple(p for p in PROPS if p in item['wear']), item['ears'], item['head']), scene)


@lru_cache(12)
def lit(what, scene):
    i, (x, y) = dressed(*what); l, t, r, b = i.getchannel('A').getbbox() or (0, 0, 1, 1)
    return belong(i.crop((l, t, r, b)), background(*scene), scene[-1]), (x - l, y - t)


def text(item, k):
    size = item['size'] * k; f = font(size); edge = max(1, round(size / 16)); l, t, r, b = f.getbbox(item['say'], stroke_width=edge)
    out = Image.new('RGBA', (int(r - l) + 2, int(b - t) + 2), CLEAR)
    ImageDraw.Draw(out).text((1 - l, 1 - t), item['say'], font=f, fill=rgb(item['colour']), stroke_width=edge, stroke_fill=INK)
    return out, (out.width / 2, out.height / 2)


def tag(item, k):
    size = item['size'] * k; f = font(size); l, t, r, b = f.getbbox(item['say']); tall = b - t; pad = size / 3; w, h = int(r - l + 3 * pad + tall), int(tall + 2 * pad)
    colour = rgb(item['colour']); dark = tuple(c // 9 for c in colour); out = Image.new('RGBA', (w, h), (*colour, 255)); d = ImageDraw.Draw(out)
    d.rectangle((0, 0, w - 1, h - 1), outline=tuple(min(255, c + 60) for c in colour), width=max(1, round(size / 24)))
    q = max(1, round(size / 7)); a, z = pad + q, pad + tall - q
    d.line((a, a, z, z), fill=dark, width=q); d.line((z, a, a, z), fill=dark, width=q); d.text((2 * pad + tall - l, pad - t), item['say'], font=f, fill=dark)
    return out, (w / 2, h / 2)


def arrow(item, k):
    long = item['size'] * k; thick = max(2, long * .075); bend = item['bend'] * long; t = np.linspace(0, 1, 60)[:, None]
    a, m, b = np.array([-long / 2, 0]), np.array([0, bend]), np.array([long / 2, 0]); line = (1 - t) ** 2 * a + 2 * t * (1 - t) * m + t ** 2 * b
    d = (b - m) / np.hypot(*(b - m)); n = np.array([-d[1], d[0]]); tip = [b + d * thick * 1.6, b - d * thick * 1.6 + n * thick * 1.9, b - d * thick * 1.6 - n * thick * 1.9]
    room = thick * 4; every = np.vstack([line, tip]); low = every.min(0) - room; size = every.max(0) + room - low
    out = Image.new('RGBA', (int(size[0] * 2), int(size[1] * 2)), CLEAR); q = ImageDraw.Draw(out); at = lambda p: tuple((p - low) * 2)     # twice the size, then shrunk
    for grow, colour in ((thick / 3, INK), (0, rgb(item['colour']))):
        for p in line[:-4]: x, y = at(p); r = thick + grow * 2; q.ellipse((x - r, y - r, x + r, y + r), fill=colour)
        q.polygon([at(p) for p in tip], fill=colour)
        if grow: q.line([at(p) for p in tip + tip[:2]], fill=colour, width=int(grow * 4), joint='curve')
    return out.resize((out.width // 2, out.height // 2), Image.LANCZOS), tuple(-low)


DRAW = dict(text=text, tag=tag, arrow=arrow)


# ---- the page

@lru_cache(12)
def background(path, changed, zoom, x, y, blur, colour, k):
    """Part of a picture, brightened, coloured and blurred so that it stays behind. Numbers from 0 to 1."""
    w, h = round(W * k), round(H * k)
    if path:
        i = Image.open(path).convert('RGB'); s = max(W / i.width, H / i.height) * zoom; bw, bh = W / s, H / s; l, t = (i.width - bw) * x, (i.height - bh) * y
        i = i.resize((w, h), Image.LANCZOS, box=(l, t, l + bw, t + bh)).filter(ImageFilter.GaussianBlur(blur * k)); a = np.asarray(i, np.float32) / 255
        a = np.clip(a / max(np.percentile(a, 99), .05), 0, 1) ** .62
    else:
        a = np.full((h, w, 3), .35, np.float32)
    if colour:
        a = .35 * a + .65 * a.mean(2, keepdims=True) * np.array(rgb(colour), np.float32) / 255 * 1.5
    return np.clip(a, 0, 1)


def light_of(back):
    """The colour of a scene's light: its brightest parts, made pale."""
    flat = back.reshape(-1, 3); m = flat.sum(1); c = flat[m >= np.percentile(m, 90)].mean(0)
    return c / c.max() * .6 + .4


def belong(i, back, k):
    """Colour a cut-out for its scene, and catch the scene's light along its edge."""
    light = light_of(back).astype(np.float32); a = np.asarray(i, np.float32) / 255; colour, alpha = a[..., :3], a[..., 3:]; tone = back.mean((0, 1)); tone = tone / tone.max()
    colour = np.clip((colour * (.72 + .28 * tone) - .5) * 1.25 + .5, 0, 1); size = max(1, round(9 * k)); m = Image.fromarray((alpha[..., 0] * 255).astype('uint8'))
    moved = m.transform(m.size, Image.AFFINE, (1, 0, size, 0, 1, -size))        # light from the upper right
    edge = np.clip(np.asarray(m, np.float32) - np.asarray(moved, np.float32), 0, 255).astype('uint8')
    edge = np.asarray(Image.fromarray(edge).filter(ImageFilter.GaussianBlur(size * .6)), np.float32)[..., None] / 255 * alpha
    colour = 1 - (1 - colour) * (1 - edge * light * .6)
    return Image.fromarray((np.dstack([colour, alpha]) * 255).astype('uint8'), 'RGBA')


def place(page, i, pivot, item, k, blur):
    """Turn a picture about its pivot and put it on the page with a shadow. Gives its box: left, top, right and bottom of the pivot."""
    l, t, r, b = i.getchannel('A').getbbox() or (0, 0, 1, 1); i = i.crop((l, t, r, b)); px, py = pivot[0] - l, pivot[1] - t
    box = [round(v / k) for v in (-px, -py, i.width - px, i.height - py)]
    if item['turn']:
        reach = int(max(np.hypot(x - px, y - py) for x in (0, i.width) for y in (0, i.height))) + 2; square = Image.new('RGBA', (2 * reach, 2 * reach), CLEAR)
        square.paste(i, (round(reach - px), round(reach - py))); i = square.rotate(item['turn'], Image.BICUBIC); px = py = reach
    x, y, drop, room = round(item['x'] * k - px), round(item['y'] * k - py), round(blur * .6), int(blur * 3) + 2         # only the part of the page it touches
    l, t, r, b = max(0, x - room), max(0, y - room), min(page.width, x + i.width + room), min(page.height, y + i.height + room + drop)
    if l < r and t < b:
        part = Image.new('RGBA', (r - l, b - t), CLEAR); part.paste(i, (x - l, y - t)); alpha = part.getchannel('A')
        page.alpha_composite(shade(alpha.transform(alpha.size, Image.AFFINE, (1, 0, 0, 0, 1, -drop)), blur, .85), (l, t)); page.alpha_composite(part, (l, t))
    return box


def side_of(item, versus):
    """Which side of the line an item is on."""
    return int(versus and item['x'] > W * (TOP + (BOTTOM - TOP) * item['y'] / H))


def draw(design, folder, k=1):
    """(the picture, a box for each item)"""
    w, h = round(W * k), round(H * k); boxes = [None] * len(design['items']); sides = []; yy, xx = (np.mgrid[0:h, 0:w] / k).astype(np.float32)
    for n, side in enumerate(design['sides'][:1 + design['versus']]):
        f = folder / side['picture'] if side['picture'] else None
        scene = (f, f and f.stat().st_mtime, side['zoom'], side['x'], side['y'], side['blur'], side['colour'], k); back = background(*scene)
        mine = [(j, i) for j, i in enumerate(design['items']) if i['type'] == 'photo' and side_of(i, design['versus']) == n]
        cx, cy = (mine[0][1]['x'], mine[0][1]['y']) if mine else (W * (.25 + .5 * n if design['versus'] else .5), H / 2)
        near = np.exp(-(((xx - np.float32(cx)) / 620) ** 2 + ((yy - np.float32(cy)) / 520) ** 2))[..., None]        # bright behind the subject, dark at the edges
        page = Image.fromarray((np.clip(back * (.45 + .75 * near) + near * light_of(back).astype(np.float32) * np.float32(.22), 0, 1) * 255).astype('uint8')).convert('RGBA')
        for j, item in mine:
            i, pivot = photo(item, k, scene); boxes[j] = place(page, i, pivot, item, k, 26 * k)
        sides.append(page)
    page = sides[0]
    if design['versus']:
        big = Image.new('L', (2 * w, 2 * h)); line = lambda d: [((TOP * w + d) * 2, 0), ((BOTTOM * w + d) * 2, 2 * h)]
        ImageDraw.Draw(big).polygon([*line(0), (2 * w, 2 * h), (2 * w, 0)], fill=255); page.paste(sides[1], (0, 0), big.resize((w, h), Image.LANCZOS))
        big = Image.new('L', (2 * w, 2 * h)); ImageDraw.Draw(big).polygon([*line(-9 * k), *line(9 * k)[::-1]], fill=255); bar = Image.new('RGBA', (w, h), (255, 255, 255, 255))
        bar.putalpha(big.resize((w, h), Image.LANCZOS)); page.alpha_composite(shade(bar.getchannel('A'), 22 * k, .9)); page.alpha_composite(bar)
    for j, item in enumerate(design['items']):
        if item['type'] != 'photo':
            i, pivot = DRAW[item['type']](item, k); boxes[j] = place(page, i, pivot, item, k, (item['size'] * .1 if item['type'] != 'arrow' else 14) * k)
    return page.convert('RGB').filter(ImageFilter.UnsharpMask(2 * k, 60, 2)), boxes
