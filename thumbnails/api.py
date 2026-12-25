"""What the Thumbnails page can ask for. Designs are in <data folder>/thumbnails/<name>/, and photos are shared by them all."""
import base64, functools, io, json, math, re, subprocess, threading
from pathlib import Path

from PIL import Image, ImageOps

import jobs
import paths
import quiet
from shorts import engine as shorts
from thumbnails import cutout, draw

OUT = paths.DATA / 'thumbnails'
drawing = threading.Lock()
BIGGEST = 2_000_000             # bytes: a thumbnail this size is accepted everywhere on YouTube
NAME = re.compile(r"[\w][\w '&!,-]{0,58}[\w!]|\w")
COLOUR = re.compile(r'#[0-9a-f]{6}')


def names():
    return sorted(f.parent.name for f in OUT.glob('*/design.json'))


def folder_of(name):
    if name not in names():
        raise LookupError('No such thumbnail')
    return OUT / name


def photos():
    return sorted((f.stem for f in draw.PHOTOS.glob('*.png')), key=str.lower)


def usable(name):
    name = ' '.join(str(name).split())
    if not NAME.fullmatch(name):
        raise ValueError('Use letters, numbers and spaces in the name')
    return name


def number(value, low, high):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('That is not a number')
    return round(min(max(value, low), high), 3)


def colour(value, empty=False):
    value = str(value).lower()
    if not (COLOUR.fullmatch(value) or empty and not value):
        raise ValueError('That is not a colour')
    return value


def cleaned(design, folder):
    """The design with every value checked, or ValueError. It comes from the page, and is drawn as it is."""
    sides, items = [], []
    for s in design['sides'][:2]:
        picture = str(s['picture'])
        if picture and picture not in [f.name for f in folder.glob('back-*')]:
            raise ValueError('That background is gone')
        sides.append(dict(picture=picture, zoom=number(s['zoom'], 1, 4), x=number(s['x'], 0, 1), y=number(s['y'], 0, 1), blur=number(s['blur'], 0, 40), colour=colour(s['colour'], True)))
    if len(sides) != 2:
        raise ValueError('A design needs two sides, even if only one shows')
    if len(design['items']) > 30:
        raise ValueError('That is too many things for one thumbnail. Remove some first.')
    for i in design['items']:
        kind = i['type']; out = dict(type=kind, x=number(i['x'], -400, 2320), y=number(i['y'], -400, 1480), turn=number(i['turn'], -180, 180))
        if kind == 'photo':
            if i['photo'] not in photos():
                raise ValueError('That photo is gone')
            low, high = (20, 420) if draw.eyes_of(i['photo']) else (80, 2600)
            out.update(photo=i['photo'], size=number(i['size'], low, high), wear=[p for p in draw.PROPS if p in i['wear']], ears=bool(i['ears']), head=number(i['head'], .7, 1.8) if i['head'] else 0)
        elif kind in ('text', 'tag'):
            out.update(say=' '.join(str(i['say']).split())[:40] or '...', size=number(i['size'], 30, 480), colour=colour(i['colour']))
        elif kind == 'arrow':
            out.update(size=number(i['size'], 120, 1400), bend=number(i['bend'], -1, 1), colour=colour(i['colour']))
        else:
            raise ValueError('Unknown item')
        items.append(out)
    return dict(versus=bool(design['versus']), sides=sides, items=items)


def start(versus):
    """A first design, to change."""
    word = lambda say, x, y, size, turn=0, colour='#ffffff': dict(type='text', say=say, x=x, y=y, size=size, turn=turn, colour=colour)
    side = lambda colour='': dict(picture='', zoom=1.6, x=.35, y=.45, blur=7, colour=colour)
    face = lambda x, y, size: [dict(type='photo', photo=p, x=x, y=y, size=size if draw.eyes_of(p) else 800, turn=0, wear=['vest', 'helmet'], ears=True, head=1) for p in sorted(photos(), key=lambda p: not draw.eyes_of(p))[:1]]
    if versus:
        return dict(versus=True, sides=[side('#ffaa5f'), side('#5fa5d7')], items=[
            *face(500, 455, 158), word('ME', 170, 150, 210, 5), word('THEM', 1500, 150, 210, -3), word('VS', 960, 560, 190, 8, '#ec2222')])
    return dict(versus=False, sides=[side(), side()], items=[*face(1390, 530, 235), word('YOUR', 400, 220, 230, 4), word('TITLE', 440, 470, 260, 4, '#ffcc3c')])


def jpeg(picture, quality=88):
    out = io.BytesIO(); picture.save(out, 'JPEG', quality=quality, subsampling=0 if quality > 88 else 2)
    return out.getvalue()


def shown(picture):
    return 'data:image/jpeg;base64,' + base64.b64encode(jpeg(picture)).decode()


def load(folder):
    return json.loads((folder / 'design.json').read_text(encoding='utf-8'))


def save(folder, design):
    (folder / 'design.json').write_text(json.dumps(design, indent=1, ensure_ascii=False), encoding='utf-8')


def export(folder):
    """The finished thumbnail, under the size YouTube takes."""
    with drawing:
        picture, _ = draw.draw(load(folder), folder)
    data = next((d for d in (jpeg(picture, q) for q in (94, 90, 85, 78)) if len(d) <= BIGGEST), None) or jpeg(picture, 65)
    f = folder / f'{folder.name}.jpg'; f.write_bytes(data)
    return f


def add_photo(name, data):
    jobs.job.update(text='Reading the photo')
    try:
        picture = Image.open(io.BytesIO(data)); picture.load()
    except Exception:
        raise RuntimeError('That photo could not be read. Use a JPG or PNG.')
    cutout.fetch(lambda t: jobs.job.update(text=t))
    jobs.job.update(text='Cutting it out')
    out = cutout.cutout(picture); draw.PHOTOS.mkdir(parents=True, exist_ok=True); out.save(draw.PHOTOS / f'{name}.png')


def video_of(data):
    f = Path(str(data['video']).strip().strip('"'))
    if not f.is_file():
        raise ValueError('No video at that path')
    return f


@functools.lru_cache(16)
def length(video, changed):
    return float(quiet.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', video], check=True, capture_output=True, text=True).stdout)


def frame(video, at, *how):
    """One picture from a video."""
    raw = quiet.run(['ffmpeg', '-v', 'error', '-ss', f'{at:.2f}', '-i', str(video), '-frames:v', '1', *how, '-f', 'image2pipe', '-c:v', 'mjpeg', '-'], check=True, stdout=subprocess.PIPE).stdout
    if not raw:
        raise ValueError('There is no picture at that time')
    return raw


def keep(folder, data):
    """Save a background picture in the design's folder. Returns its name."""
    n = 1 + max([int(re.sub(r'\D', '', f.stem) or 0) for f in folder.glob('back-*')], default=0); f = folder / f'back-{n}.jpg'; f.write_bytes(data)
    return f.name


def get(page, parts):
    if parts == ['api', 'all']:
        page.reply(dict(designs=names(), photos=[dict(name=p, eyes=draw.eyes_of(p)) for p in photos()], props=list(draw.PROPS),
                        videos=[dict(name=p.parent.name, path=json.loads(p.read_text(encoding='utf-8'))['video']) for p in sorted(shorts.OUT.glob('*/clips.json'))]))
    elif parts == ['api', 'job']:
        page.reply(jobs.seen_by('thumbnails'))
    elif len(parts) == 3 and parts[:2] == ['api', 'design']:
        page.reply(load(folder_of(parts[2])))
    elif len(parts) == 2 and parts[0] == 'photo' and parts[1] in photos():
        page.reply((draw.PHOTOS / f'{parts[1]}.png').read_bytes(), kind='image/png')
    else:
        raise LookupError('Not found')


def post(page, parts, data):
    what, name = (parts[1], parts[2] if len(parts) > 2 else '') if len(parts) > 1 and parts[0] == 'api' else ('', '')
    if isinstance(data, bytes) != (what in ('add-photo', 'picture')):
        raise ValueError('Not what was expected')
    if what == 'new':
        name = usable(data['name'])
        if name.lower() in [n.lower() for n in names()]:
            raise ValueError('There is a thumbnail with that name already')
        (OUT / name).mkdir(parents=True, exist_ok=True); save(OUT / name, start(bool(data['versus']))); page.reply(dict(name=name))
    elif what == 'design':
        folder = folder_of(name); design = cleaned(data, folder)
        with drawing:
            save(folder, design); picture, boxes = draw.draw(design, folder, .5)
        page.reply(dict(design=design, boxes=boxes, picture=shown(picture)))
    elif what == 'export':
        page.reply(dict(file=str(export(folder_of(name)))))
    elif what == 'add-photo':
        name = usable(re.sub(r'[^\w -]', ' ', name))
        if name in photos():
            raise ValueError('There is a photo with that name already')
        jobs.start('thumbnails', name, lambda: add_photo(name, data)); page.reply(jobs.job)
    elif what == 'eyes':
        if name not in photos():
            raise LookupError('No such photo')
        eyes = data['eyes'] and sorted([[number(v, 0, 2000) for v in p[:2]] for p in data['eyes'][:2]])
        if eyes and (len(eyes) != 2 or math.dist(*eyes) < 8):
            raise ValueError('Click each eye once')
        (draw.PHOTOS / f'{name}.json').write_text(json.dumps(dict(eyes=eyes))); page.reply({})
    elif what == 'look':
        video = video_of(data); long = length(str(video), video.stat().st_mtime); at = number(data['at'], 0, max(0, long - .5))
        page.reply(dict(length=long, picture='data:image/jpeg;base64,' + base64.b64encode(frame(video, at, '-vf', 'scale=640:-2')).decode()))
    elif what == 'frame':
        folder = folder_of(name); video = video_of(data); page.reply(dict(picture=keep(folder, frame(video, number(data['at'], 0, 1e6), '-q:v', '2'))))
    elif what == 'picture':
        folder = folder_of(name)
        try:
            picture = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGB')
        except Exception:
            raise ValueError('That picture could not be read. Use a JPG or PNG.')
        picture.thumbnail((3840, 3840)); page.reply(dict(picture=keep(folder, jpeg(picture, 92))))
    else:
        raise LookupError('Not found')
