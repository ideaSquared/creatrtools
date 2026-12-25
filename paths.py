"""Where things are kept. The creator's videos, photos and pictures never go in the program's own folder."""
import os, sys, winreg
from pathlib import Path

ROOT = Path(__file__).parent
SETTING = r'Software\CreatrTools'         # in the registry, which stays when the app is updated. The uninstaller reads it too


def kept():
    """The folder the user chose, or ''."""
    try:
        return winreg.QueryValue(winreg.HKEY_CURRENT_USER, SETTING + r'\Folder')
    except OSError:
        return ''


def keep(folder):
    winreg.SetValue(winreg.HKEY_CURRENT_USER, SETTING + r'\Folder', winreg.REG_SZ, str(folder))


DATA = Path(os.environ.get('CREATRTOOLS_DATA') or kept() or Path.home() / 'CreatrTools')
MODELS = DATA / 'models'
INSTALLED = getattr(sys, 'frozen', False)         # running as the installed app, which brings its own ffmpeg
if INSTALLED:
    os.environ['PATH'] = f"{ROOT / 'ffmpeg'};{os.environ['PATH']}"
