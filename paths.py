"""Where the app keeps what it downloads. That never goes in the program's own folder."""
import os, sys, winreg
from pathlib import Path

ROOT = Path(__file__).parent
SETTING = r'Software\CreatrTools'         # in the registry, where the installer puts the folder that the user chose. The uninstaller reads it too


def kept():
    """The folder the user chose, or ''."""
    try:
        return winreg.QueryValue(winreg.HKEY_CURRENT_USER, SETTING + r'\Folder')
    except OSError:
        return ''


DATA = Path(os.environ.get('CREATRTOOLS_DATA') or kept() or Path.home() / 'CreatrTools')
MODELS = DATA / 'models'
INSTALLED = getattr(sys, 'frozen', False)         # running as the installed app, which brings its own ffmpeg
if INSTALLED:
    os.environ['PATH'] = f"{ROOT / 'ffmpeg'};{os.environ['PATH']}"
