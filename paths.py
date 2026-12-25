"""Where things are kept. The creator's videos, photos and pictures never go in the program's own folder."""
import os
from pathlib import Path

ROOT = Path(__file__).parent
DATA = Path(os.environ.get('CREATRTOOLS_DATA') or Path.home() / 'CreatrTools')
MODELS = DATA / 'models'
