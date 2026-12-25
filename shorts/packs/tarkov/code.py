"""Escape from Tarkov: how each raid ended, from the RAID ENDED screen, and which parts of a clip are in a raid."""
import re, subprocess

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from shorts import look, screen

TITLE = (700, 120, 610, 0)      # width, height, x and y of the RAID ENDED title in a 1920x1080 picture


def keyframes(video, vf, size):
    """[(time, picture)] for the video's keyframes, a few seconds apart, which is quick because the rest are skipped."""
    times = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-skip_frame', 'nokey', '-show_entries', 'frame=pts_time',
                            '-of', 'csv=p=0', str(video)], check=True, capture_output=True, text=True).stdout
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-skip_frame', 'nokey', '-i', str(video), '-vf', f'{vf},format=gray',
                          '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'], check=True, stdout=subprocess.PIPE).stdout
    return list(zip([float(t) for t in re.findall(r'[\d.]+', times)], np.frombuffer(raw, np.uint8).reshape(-1, *size)))


def outcome(text):
    text = ''.join(text).lower()
    if 'killlist' in text:
        return ''               # the next page, which lists others who were killed
    return 'death' if 'killed' in text and 'action' in text else 'extraction' if 'survived' in text else ''


def find(video):
    """[{at, kind}], where at is when the end screen was first seen and kind is death or extraction."""
    small = keyframes(video, f'scale={look.W}:{look.H}:flags=area', (look.H, look.W))
    raid = look.hotbar(np.array([p for _, p in small], float))
    if not raid.any():
        return []                       # not Tarkov
    w, h, x, y = TITLE
    titles = keyframes(video, f'scale=1920:1080,crop={w}:{h}:{x}:{y}', (h, w))
    engine = screen.reader()
    found, before = [], False
    for (t, title), playing in zip(titles, raid):
        ended = False
        if not playing and title.max() > 100:       # skip black pictures
            said = engine(np.repeat(title[:, :, None], 3, 2)).txts or ()
            ended = 'raidended' in re.sub('[^a-z]', '', ''.join(said).lower())
        if ended and not before:
            for at in (t - 5, t - 3.5, t - 2, t, t + 2):        # the result page may fall between two keyframes
                if kind := outcome(screen.read(engine, video, max(0, at))):
                    found.append(dict(at=round(at, 1), kind=kind))
                    break
        before = ended
    return found


def inside(spans, length):
    """The spans drawn in a little, as a menu can open between two of the pictures looked at. Blips under a second go."""
    spans = [[round(a + 0.2, 2) if a > 0 else a, round(b - 0.2, 2) if b < length else b] for a, b in spans]
    return [[a, b] for a, b in spans if b - a >= 1]


def examine(video, start, end, found=False):
    """found: raids are known to show elsewhere in this video, so a clip without one is all menus."""
    pictures = look.frames(video, start, end)
    raid = look.in_raid(pictures)
    if not (found or raid.any()):
        return look.plain(video, start, end)
    return dict(hud=True, raid=inside(look.spans(raid), end - start), lift=look.lift(pictures[raid] if raid.any() else pictures))


def card(video, at, kind):
    """The RAID ENDED screen as a 1080x1920 picture. It can be up for only a second, so this takes its best moment."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(max(0, at - 0.6)), '-t', '2.6', '-i', str(video), '-vf', 'fps=10,scale=1920:1080:flags=lanczos',
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], check=True, stdout=subprocess.PIPE).stdout
    pictures = np.frombuffer(raw, np.uint8).reshape(-1, 1080, 1920, 3)
    main, other = (0, 1) if kind == 'death' else (1, 2)
    banner = pictures[:, 645:685, 780:985].astype(float)
    lit = (banner[..., main] - banner[..., other]).mean((1, 2))         # the coloured banner, gone on the next pages
    body = pictures[:, 110:560, 880:1040].astype(float).std((1, 2, 3))      # the character loads in last
    best = Image.fromarray(pictures[np.argmax(np.where(lit > lit.max() * 0.9, body, 0))])

    def strip(half, top, bottom):
        """The middle of the screen, from half to the left of centre to half to the right, as wide as the short."""
        part = best.crop((960 - half, top, 960 + half, bottom))
        return part.resize((1080, round(part.height * 540 / half)), Image.LANCZOS).filter(ImageFilter.UnsharpMask(2, 90, 2))
    out = strip(304, 0, 1080)
    grow = 540 / 304
    if kind == 'death':                 # who did it, and the lost items, are wider than the short
        line = np.array(best.crop((300, 575, 1620, 600)).convert('L')).max(0) > 110
        reach = np.abs(np.flatnonzero(line) + 300 - 960).max(initial=300) + 16
        tall = 57 * reach / 304             # shrinking it to fit must still cover the line underneath
        out.paste(strip(int(reach), int(588 - tall / 2), int(588 + tall / 2)), (0, round(557 * grow)))
        out.paste(strip(490, 785, 890), (0, round(785 * grow)))
        shade = [(0, 0), (1500, 0), (1512, 255)]
    else:
        shade = [(0, 0), (1480, 0), (1620, 255)]
    dark = np.interp(np.arange(1920), *zip(*shade)).astype(np.uint8)
    out = ImageEnhance.Brightness(out.crop((0, 0, 1080, 1920))).enhance(1.25)
    out.paste((0, 0, 0), (0, 0), Image.fromarray(np.repeat(dark[:, None], 1080, 1)))
    return out
