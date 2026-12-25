"""Build the Mac app, dist/CreatrTools-<version>.dmg. Only on a Mac with an Apple chip.

    python installer/build_mac.py

Needs requirements.txt, requirements-build.txt and Apple's command line tools.
"""
import os, plistlib, shutil, subprocess, tarfile
from pathlib import Path

from build import BUILD, DIST, VERSION, freeze, get, licences

APP = DIST / 'CreatrTools.app'
OLDEST = '14.0'                 # the oldest macOS it runs on. onnxruntime, which finds the speech, needs this one
# ffmpeg's source, and its SHA-256
FFMPEG = ('https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz', '1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433')
OPTIONS = ['--disable-autodetect', '--enable-zlib', '--disable-network', '--disable-doc', '--disable-ffplay', '--disable-debug']
NOTE = f"""ffmpeg and ffprobe (in Contents/Frameworks/ffmpeg) are FFmpeg 9.1, licensed under the GNU Lesser General Public License,
version 2.1 or later: see COPYING.LGPLv2.1 in this folder.
They are separate programs, which CreatrTools runs. They are not part of CreatrTools.

They were built from this source, unchanged: {FFMPEG[0]}
with: ./configure {' '.join(OPTIONS)}
"""


def ffmpeg():
    folder, source = BUILD / 'ffmpeg', BUILD / 'ffmpeg-9.1'
    if (folder / 'ffprobe').exists():
        return
    with tarfile.open(get(FFMPEG[0], 'ffmpeg.tar.xz', FFMPEG[1])) as t:
        t.extractall(BUILD, filter='data')
    env = {**os.environ, 'MACOSX_DEPLOYMENT_TARGET': OLDEST}
    subprocess.run(['./configure', *OPTIONS], cwd=source, env=env, check=True)
    subprocess.run(['make', f'-j{os.cpu_count()}'], cwd=source, env=env, check=True, stdout=subprocess.DEVNULL)
    folder.mkdir(exist_ok=True)
    for f in ('LICENSE.md', 'COPYING.LGPLv2.1', 'ffmpeg', 'ffprobe'):
        shutil.copy(source / f, folder / f)


def finish():
    """Say what the app is and why it asks for folders. Then sign it again, without a name, because an app with an Apple chip must have a signature that fits."""
    file = APP / 'Contents/Info.plist'
    info = plistlib.loads(file.read_bytes())
    info |= dict(CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION, LSMinimumSystemVersion=OLDEST)
    info |= {f'NS{place}UsageDescription': 'CreatrTools saves the subtitles beside your video.'
             for place in ('DesktopFolder', 'DocumentsFolder', 'DownloadsFolder', 'RemovableVolumes', 'NetworkVolumes')}
    file.write_bytes(plistlib.dumps(info))
    subprocess.run(['codesign', '--force', '--deep', '--sign', '-', str(APP)], check=True)
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(APP)], check=True)


def main():
    BUILD.mkdir(exist_ok=True)
    ffmpeg()
    freeze(programs=('ffmpeg', 'ffprobe'))
    licences(APP / 'Contents/Resources/licences', ('LICENSE.md', 'COPYING.LGPLv2.1'), NOTE, Path(os.__file__).parent / 'LICENSE.txt')
    finish()
    disk, image = BUILD / 'disk', DIST / f'CreatrTools-{VERSION}.dmg'
    shutil.rmtree(disk, ignore_errors=True)
    shutil.copytree(APP, disk / APP.name, symlinks=True)
    (disk / 'Applications').symlink_to('/Applications')
    subprocess.run(['hdiutil', 'create', '-volname', 'CreatrTools', '-srcfolder', str(disk), '-format', 'UDZO', '-ov', str(image)], check=True)
    print(f'{image}: {image.stat().st_size / 1e6:.0f} MB')


if __name__ == '__main__':
    main()
