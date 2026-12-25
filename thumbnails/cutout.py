"""Cut the subject out of a photo, on this computer. No graphics card needed."""
import hashlib, os, urllib.request
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps

import paths

MODEL = paths.MODELS / 'birefnet.onnx'
ADDRESS = 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx'
CHECK = '5600024376f572a557870a5eb0afb1e5961636bef4e1e22132025467d0f03333'        # SHA-256
MEAN, SPREAD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)     # what the model was trained to expect


def fetch(say):
    """Download the model the first time it is needed."""
    if MODEL.exists():
        return
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    part, seen = MODEL.with_suffix('.part'), hashlib.sha256()
    with urllib.request.urlopen(ADDRESS, timeout=60) as r, part.open('wb') as f:
        size, got = int(r.headers['Content-Length']), 0
        while block := r.read(1 << 20):
            f.write(block); seen.update(block); got += len(block)
            say(f'Getting the cutout model, only this once: {got * 100 // size}%')
    if seen.hexdigest() != CHECK:
        part.unlink()
        raise RuntimeError('The cutout model did not download properly. Try again.')
    os.replace(part, MODEL)


@lru_cache(1)
def session():
    import onnxruntime
    return onnxruntime.InferenceSession(str(MODEL), providers=['CPUExecutionProvider'])


def cutout(photo):
    """The photo with everything but the subject see-through."""
    photo = ImageOps.exif_transpose(photo).convert('RGB')
    photo.thumbnail((2000, 2000))
    x = (np.asarray(photo.resize((1024, 1024), Image.LANCZOS), np.float32) / 255 - MEAN) / SPREAD
    s = session()
    y = s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0].squeeze()
    if y.min() < 0 or y.max() > 1:
        y = 1 / (1 + np.exp(-np.clip(y, -50, 50)))
    if y.max() < 0.5:
        raise RuntimeError('Could not find anything to cut out in that photo')
    photo.putalpha(Image.fromarray((y / y.max() * 255).astype('uint8')).resize(photo.size, Image.LANCZOS))
    return photo
