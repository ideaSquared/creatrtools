"""Where things are kept. The creator's videos, photos and pictures never go in the program's own folder."""
import os, sys
from pathlib import Path

ROOT = Path(__file__).parent
DATA = Path(os.environ.get('CREATRTOOLS_DATA') or Path.home() / 'CreatrTools')
MODELS = DATA / 'models'
INSTALLED = getattr(sys, 'frozen', False)         # running as the installed app, which brings its own ffmpeg
if INSTALLED:
    os.environ['PATH'] = f"{ROOT / 'ffmpeg'};{os.environ['PATH']}"
