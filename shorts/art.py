"""Draws art/shade.png, the dark top and bottom laid over a raid. The app's preview and ffmpeg both use it.

    python shorts/art.py
"""
from pathlib import Path

import numpy as np
from PIL import Image

SHADE = [(0, 255), (255, 255), (560, 60), (700, 0), (1500, 0), (1920, 235)]        # how dark, from the top down

if __name__ == '__main__':
    dark = np.interp(np.arange(1920), *zip(*SHADE)).astype('uint8')
    picture = np.zeros((1920, 1080, 4), 'uint8')
    picture[..., 3] = dark[:, None]
    Image.fromarray(picture).save(Path(__file__).parent / 'art/shade.png')
