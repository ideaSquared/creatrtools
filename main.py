"""CreatrTools: open the app.

    python main.py                 in its own window
    python main.py --browser       in the browser, at http://127.0.0.1:8770, for working on it
"""
import shutil, sys, threading, webbrowser

import server
from shorts import engine

KINDS = {'video': ('Videos (*.mp4;*.mov;*.webm)',)}


class Bridge:
    """What the pages can ask the window for."""

    def pick(self, kind):
        """Let the user choose a file. Returns its path, or ''."""
        import webview
        found = webview.windows[0].create_file_dialog(webview.FileDialog.OPEN, file_types=KINDS[kind])
        return found[0] if found else ''


def export():
    """The installed app starts itself to render one clip. What this prints is shown on the page."""
    try:
        engine.main()
    except Exception as e:
        print(e, flush=True)
        sys.exit(1)


def main():
    if '--export' in sys.argv:
        return export()
    if not shutil.which('ffmpeg'):
        sys.exit('CreatrTools needs ffmpeg. On Windows: winget install ffmpeg')
    browser = '--browser' in sys.argv
    s = server.serve(8770 if browser else 0)
    address = f'http://127.0.0.1:{s.server_port}'
    if browser:
        print(address, ' (Ctrl+C to stop)', flush=True)
        webbrowser.open(address)
        try:
            s.serve_forever()
        except KeyboardInterrupt:
            pass
        return
    import webview
    threading.Thread(target=s.serve_forever, daemon=True).start()
    webview.create_window('CreatrTools', address, js_api=Bridge(), width=1480, height=940, min_size=(900, 640))
    webview.start()


if __name__ == '__main__':
    main()
