"""CreatrTools: open the app.

    python main.py                 in its own window
    python main.py --browser       in the browser, at http://127.0.0.1:8770, for working on it
"""
import shutil, sys, threading, webbrowser

import server
from shorts import engine


def choose(kind, several):
    """Let the user choose files, in the window."""
    import webview
    name, endings = server.KINDS[kind]
    found = webview.windows[0].create_file_dialog(webview.FileDialog.OPEN, allow_multiple=several, file_types=(f"{name} ({endings.replace(' ', ';')})",))
    return list(found or [])


def choose_folder():
    import webview
    return list(webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER) or [])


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
    server.choose, server.choose_folder = choose, choose_folder
    threading.Thread(target=s.serve_forever, daemon=True).start()
    webview.create_window('CreatrTools', address, width=1480, height=940, min_size=(900, 640))
    webview.start()


if __name__ == '__main__':
    main()
