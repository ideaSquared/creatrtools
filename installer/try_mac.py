"""Try the Mac app as a user gets it: copy it out of the .dmg, open it, and subtitle a short clip. Pictures of the screen go in build/.

    python installer/try_mac.py

It downloads the smaller speech model, as the app does the first time.
"""
import json, re, shutil, subprocess, tempfile, threading, time, urllib.request
from pathlib import Path

from build import BUILD, DIST, VERSION

SAID = 'Hello and welcome back. Today we are baking a chocolate cake with strawberries.'


def run(*what):
    return subprocess.run([str(x) for x in what], check=True, stdout=subprocess.PIPE, text=True).stdout


def wait(what, look, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if found := look():
            return found
        time.sleep(1)
    raise SystemExit(f'Waited {seconds} seconds for {what}')


def main():
    folder = Path(tempfile.mkdtemp())
    app, disk = folder / 'CreatrTools.app', folder / 'disk'
    run('hdiutil', 'attach', DIST / f'CreatrTools-{VERSION}.dmg', '-mountpoint', disk, '-nobrowse')
    shutil.copytree(disk / app.name, app, symlinks=True)
    run('hdiutil', 'detach', disk)
    run('say', '-o', folder / 'said.aiff', SAID)
    video = folder / 'clip.mp4'
    run(app / 'Contents/Frameworks/ffmpeg/ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=320x180:d=10', '-i', folder / 'said.aiff', video)

    find = lambda *what: subprocess.run([str(x) for x in what], capture_output=True, text=True).stdout
    pid = lambda: find('pgrep', '-f', app.resolve() / 'Contents/MacOS/CreatrTools').strip()

    def start():
        run('open', app)
        wait('the app', pid, 60)
        return wait('its server', lambda: re.search(r':(\d+) \(LISTEN\)', find('lsof', '-a', '-p', pid(), '-iTCP', '-sTCP:LISTEN', '-nP')), 60)[1]
    port = start()

    def ask(path, **data):
        body = json.dumps(data).encode() if data else None
        with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/{path}', body, {'Content-Type': 'application/json'})) as r:
            return json.load(r)

    ask('make', video=str(video), faster=True, hide=True)
    time.sleep(3)
    run('screencapture', '-x', BUILD / 'screen-working.png')

    def done():
        item = ask('queue')[0]
        print(item, flush=True)
        if item['state'] == 'failed':
            raise SystemExit(item['text'])
        return item['file']
    made = Path(wait('the subtitles', done, 600))
    text = made.read_text(encoding='utf-8')
    print(text)
    time.sleep(3)
    run('screencapture', '-x', BUILD / 'screen-done.png')
    assert made == video.with_suffix('.srt') and 'chocolate' in text.lower() and 'strawberries' in text.lower()
    running = find('pgrep', '-fl', app.resolve() / 'Contents/MacOS/CreatrTools').splitlines()
    print(*running, sep='\n')
    assert len([x for x in running if 'resource_tracker' not in x]) == 1, 'The app was opened twice'
    ask('show', id=ask('queue')[0]['id'])
    time.sleep(3)
    run('screencapture', '-x', BUILD / 'screen-show.png')
    run('osascript', '-e', f'tell application "{app}" to quit')
    wait('the app to close', lambda: not pid(), 20)
    print('closed')
    port = start()
    time.sleep(3)
    threading.Thread(target=ask, args=('choose',), kwargs=dict(now=True), daemon=True).start()
    time.sleep(5)
    run('screencapture', '-x', BUILD / 'screen-choose.png')
    run('kill', '-9', pid())


if __name__ == '__main__':
    main()
