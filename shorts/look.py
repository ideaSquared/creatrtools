"""What each part of a clip looks like: in a raid or in a menu, and how dark."""
import subprocess

import numpy as np

import quiet

FPS, W, H = 5, 160, 90
HOTBAR = (slice(0, 8), slice(48, 122))      # where Tarkov draws the item slots, in a 160x90 picture
# How bright each column of that strip is in a raid. Raids match this at 0.8 or more, menus at 0.3 or less.
SLOTS = np.array([50, 46, 13, 13, 13, 10, 48, 60, 27, 22, 23, 15, 34, 51, 21, 14, 13, 15, 143, 138, 113, 107, 111, 119, 87,
                  51, 34, 13, 14, 17, 7, 24, 51, 30, 13, 13, 17, 17, 51, 37, 13, 13, 13, 13, 50, 43, 13, 13, 13, 9, 49, 49,
                  12, 13, 13, 13, 40, 50, 17, 13, 13, 14, 30, 50, 23, 12, 13, 14, 24, 49, 30, 12, 13, 17], float)
MATCH = 0.6
SELECTED, WIDTH = 18, 7         # where the chosen slot (2) is lit up in SLOTS, and how wide that is
# The HUD pieces worth keeping: x, y, width, height in a 1920x1080 picture, the same in the 1080 wide short, then what counts
# as black and how much to brighten the rest. They are laid over the play by keeping whichever is lighter.
HUD = [(14, 10, 116, 242, 14, 150, 165, 344, 20, 1.9),          # health
       (571, 1, 374, 97, 192, 168, 872, 226, 12, 1.12),         # items
       (22, 1006, 180, 40, 196, 410, 420, 94, 18, 1.5)]         # noise and stamina
HUD_AREA = 520                  # how far down the short they reach
HUD_BOTTOM = 112                # the game below this line has no item bar in it
TARGET = 0.17                               # how bright an average raid frame should end up, from 0 to 1


def frames(video, start, end):
    raw = quiet.run(['ffmpeg', '-v', 'error', '-ss', str(start), '-t', str(end - start), '-i', str(video), '-vf',
                          f'fps={FPS},scale={W}:{H}:flags=area,format=gray', '-f', 'rawvideo', '-'],
                         check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(float)


def bars():
    """SLOTS with nothing chosen, then with each of the five weapon slots chosen."""
    lit = SLOTS[SELECTED:SELECTED + WIDTH]
    plain = SLOTS.copy()
    plain[SELECTED:SELECTED + WIDTH] = SLOTS[62:62 + WIDTH]
    out = [plain]
    for i in range(5):
        bar = plain.copy()
        at = round(i * 74 / 12)         # slots are 74 pixels apart in a 1920 wide picture, 12 to a column here
        bar[at:at + WIDTH] = lit
        out.append(bar)
    return np.array(out)


def hotbar(pictures):
    """True for each picture with the hotbar, whichever slot is chosen."""
    strip = pictures[(slice(None), *HOTBAR)].mean(1)
    strip = strip - strip.mean(1, keepdims=True)
    slots = bars()
    slots = slots - slots.mean(1, keepdims=True)
    alike = strip @ slots.T / (np.linalg.norm(strip, axis=1)[:, None] * np.linalg.norm(slots, axis=1) + 1e-6)
    return alike.max(1) > MATCH


def in_raid(pictures):
    """The same, ignoring flickers shorter than about half a second."""
    padded = np.pad(hotbar(pictures).astype(int), 3, mode='edge')
    return np.convolve(padded, np.ones(7, int), 'valid') >= 4


def spans(flags):
    """[True, True, False, ...] -> [[from, to], ...] in seconds."""
    edges = np.flatnonzero(np.diff(np.r_[0, np.asarray(flags, int), 0]))
    return [[round(float(a) / FPS, 2), round(float(b) / FPS, 2)] for a, b in zip(edges[::2], edges[1::2])]


def lift(pictures):
    """The power that brings these pictures up to TARGET: 1 leaves them alone, lower is brighter."""
    if not len(pictures):
        return 1.0
    mean = float(np.clip(np.median(pictures.mean((1, 2))) / 255, 0.01, 0.99))
    return round(float(np.clip(np.log(TARGET) / np.log(mean), 0.5, 1)), 2)


def plain(video, start, end, found=False):
    """For a video with no HUD to look for: all of it is play."""
    return dict(hud=False, raid=[[0, round(end - start + 1, 2)]], lift=1.0)
