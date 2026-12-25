"""For working on the app: opens it in the browser, and starts it again when a Python file changes.

    python dev.py

Pages in web/ only need a refresh. A long job is left to finish first.
"""
import os, subprocess, sys, threading, time, webbrowser

import paths

PORT, AGAIN = 8770, 3


def code():
    return {f: f.stat().st_mtime for where in ('*.py', 'shorts/**/*.py', 'thumbnails/**/*.py') for f in paths.ROOT.glob(where)}


def wait(before):
    while code() == before:
        time.sleep(0.5)


def app():
    before = code()
    import jobs, server

    def watch():
        wait(before)
        while jobs.job['running']:
            time.sleep(0.5)
        os._exit(AGAIN)
    threading.Thread(target=watch, daemon=True).start()
    server.serve(PORT).serve_forever()


def main():
    print(f'http://127.0.0.1:{PORT}  (Ctrl+C to stop)', flush=True)
    webbrowser.open(f'http://127.0.0.1:{PORT}')
    while True:
        before = code()
        if subprocess.run([sys.executable, __file__, 'app']).returncode == AGAIN:
            print('Changed, so started again', flush=True)
        else:
            print('Stopped by the error above. Waiting for a change', flush=True)
            wait(before)


if __name__ == '__main__':
    try:
        app() if 'app' in sys.argv else main()
    except KeyboardInterrupt:
        pass
