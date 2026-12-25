"""Build the Windows installer, dist/CreatrTools-Setup-<version>.exe.

    .venv/Scripts/python installer/build.py

Needs requirements.txt, requirements-build.txt and NSIS.
"""
import ast, os, re, shutil, subprocess, sys, zipfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fetch import fetch

VERSION = '0.1.0'
HERE, BUILD, DIST = ROOT / 'installer', ROOT / 'build', ROOT / 'dist'
APP = DIST / 'CreatrTools'
MAKENSIS = 'C:/Program Files (x86)/NSIS/makensis.exe'
# ffmpeg: where it comes from, and its SHA-256
FFMPEG = ('https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip',
          'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd')
# Microsoft's small installer for WebView2, which draws the window. It changes, so its signature is checked instead.
WEBVIEW2 = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703'
# licences that these packages leave out of their Python downloads: address, SHA-256
MISSING = {
    'ctranslate2': ('https://raw.githubusercontent.com/OpenNMT/CTranslate2/v4.9.5/LICENSE',
                    '54aa79d9fe3c09e67a16dcd95b9e88676405a6ec174efda31036983cf7672ecb'),
    'tokenizers': ('https://raw.githubusercontent.com/huggingface/tokenizers/v0.23.3/LICENSE',
                   'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4'),
    'proxy_tools': ('https://raw.githubusercontent.com/jtushman/proxy_tools/db43f1e35d4f90a65c5a4d56d9e9af88212ec6e6/LICENSE.txt',
                    'a428fb8a2e762af3eb0a6edbbb88e9b42ccfee80fd9b423958bcacf9b9abbfe4'),
}
NOTE = """ffmpeg.exe and ffprobe.exe (in _internal\\ffmpeg) are the FFmpeg 9.1 "essentials" build by Gyan Doshi (www.gyan.dev).
They are licensed under the GNU General Public License, version 3: see LICENSE in this folder.
They are separate programs, which CreatrTools runs. They are not part of CreatrTools.

The build, unchanged: {}
Its details, and the versions of the libraries in it, are in README.txt in this folder.
FFmpeg's source: https://github.com/FFmpeg/FFmpeg and https://ffmpeg.org/download.html
""".format(FFMPEG[0])


def get(address, name, check=''):
    to = BUILD / name
    fetch(address, to, lambda text: print(text, end='\r'), name, check)
    return to


def downloads():
    """ffmpeg's files, unpacked, and the WebView2 installer."""
    folder = BUILD / 'ffmpeg'
    with zipfile.ZipFile(get(FFMPEG[0], 'ffmpeg.zip', FFMPEG[1])) as z:
        folder.mkdir(exist_ok=True)
        for inside in z.namelist():
            name = inside.split('/', 1)[-1]
            if name in ('bin/ffmpeg.exe', 'bin/ffprobe.exe', 'LICENSE', 'README.txt'):
                (folder / Path(name).name).write_bytes(z.read(inside))
    (BUILD / 'MicrosoftEdgeWebview2Setup.exe').unlink(missing_ok=True)          # always the current one
    webview2 = get(WEBVIEW2, 'MicrosoftEdgeWebview2Setup.exe')
    env = {k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}      # PowerShell 7's would stop the check loading
    signed = subprocess.run(['powershell', '-NoProfile', '-Command',
                             '$s = Get-AuthenticodeSignature -LiteralPath $env:FILE; "$($s.Status)|$($s.SignerCertificate.Subject)"'],
                            env={**env, 'FILE': str(webview2)}, capture_output=True, text=True, check=True).stdout.strip()
    if not (signed.startswith('Valid|') and re.search(r'[|,] ?O=Microsoft Corporation(,|$)', signed)):
        webview2.unlink()
        raise SystemExit(f'The WebView2 installer is not signed by Microsoft: {signed}')


def freeze(entry=ROOT / 'main.py', dist=DIST):
    """PyInstaller: a folder with CreatrTools.exe in it."""
    packs = [f for f in (ROOT / 'shorts/packs').rglob('*') if f.is_file() and '__pycache__' not in f.parts]
    data = [(ROOT / f, f) for f in ('web', 'thumbnails/fonts', 'thumbnails/props')]
    data += [(f, f.parent.relative_to(ROOT).as_posix()) for f in (ROOT / 'shorts/art/shade.png', *packs)]
    data += [(BUILD / 'ffmpeg' / f, 'ffmpeg') for f in ('ffmpeg.exe', 'ffprobe.exe')]
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed', '--name', 'CreatrTools',
                    '--icon', str(HERE / 'icon.ico'), '--distpath', str(dist), '--workpath', str(BUILD / 'pyinstaller'),
                    '--specpath', str(BUILD), '--paths', str(ROOT),
                    # what it prints is read through a pipe as UTF-8, as it comes
                    '--python-option', 'X utf8', '--python-option', 'u',
                    *(x for source, to in data for x in ('--add-data', f'{source}{os.pathsep}{to}')),
                    *(x for f in packs if f.name == 'code.py' for x in ('--hidden-import', f'shorts.packs.{f.parent.name}.code')),
                    *(x for name in ('rapidocr', 'faster_whisper') for x in ('--collect-data', name)),
                    *(x for name in ('av', 'nvidia', 'tkinter') for x in ('--exclude-module', name)),
                    str(entry)], check=True, cwd=ROOT)
    for f in (dist / 'CreatrTools').rglob('opencv_videoio_ffmpeg*.dll'):        # OpenCV's video reader. ffmpeg does that here
        f.unlink()


def bundled():
    """The Python packages that PyInstaller took files from, going by its own lists."""
    owner = {os.path.normcase(os.path.abspath(d.locate_file(f))): d for d in metadata.distributions() for f in d.files or ()}
    found = {'pyinstaller': metadata.distribution('pyinstaller')}              # its starting code is in the .exe

    def look(x):
        if isinstance(x, (list, tuple)):
            for y in x:
                look(y)
        elif isinstance(x, str) and (d := owner.get(os.path.normcase(x))):
            found[d.metadata['Name']] = d
    for toc in (BUILD / 'pyinstaller/CreatrTools').glob('*.toc'):
        look(ast.literal_eval(toc.read_text(encoding='utf-8')))
    return found


def licences():
    to = APP / 'licences'
    (to / 'ffmpeg').mkdir(parents=True)
    for f in ('LICENSE', 'README.txt'):
        shutil.copy(BUILD / 'ffmpeg' / f, to / 'ffmpeg' / f)
    (to / 'ffmpeg/which-build.txt').write_text(NOTE, encoding='utf-8')
    shutil.copy(Path(sys.base_prefix) / 'LICENSE.txt', to / 'Python.txt')
    for name, d in sorted(bundled().items()):
        folder = to / f'{name}-{d.version}'
        folder.mkdir()
        for f in d.files:
            if re.search('licen[cs]|copying|notice', f.as_posix(), re.I) and f.suffix not in ('.py', '.pyc', '.pyd'):
                shutil.copy(d.locate_file(f), folder / '_'.join(p for p in f.parts if p != '..'))
        if name in MISSING:
            address, check = MISSING[name]
            shutil.copy(get(address, f'licence-{name}.txt', check), folder / 'LICENSE.txt')
        if not any(folder.iterdir()):
            raise SystemExit(f'No licence text for {name}. Add it to MISSING.')


def main():
    BUILD.mkdir(exist_ok=True)
    downloads()
    freeze()
    licences()
    size = sum(f.stat().st_size for f in APP.rglob('*') if f.is_file())
    setup = DIST / f'CreatrTools-Setup-{VERSION}.exe'
    subprocess.run([MAKENSIS, '/V2', f'/DVERSION={VERSION}', f'/DSIZE={size // 1024}', f'/DAPP={APP}', f'/DOUT={setup}',
                    f"/DWEBVIEW2={BUILD / 'MicrosoftEdgeWebview2Setup.exe'}", str(HERE / 'setup.nsi')], check=True)
    print(f'{setup}: {setup.stat().st_size / 1e6:.0f} MB, {size / 1e6:.0f} MB unpacked')


if __name__ == '__main__':
    main()
