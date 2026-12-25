"""CreatrTools: open the app.

    python main.py                 in its own window
    python main.py --browser       in the browser, at http://127.0.0.1:8770, for working on it
"""
import multiprocessing, shutil, sys, threading, webbrowser

import server


def choose():
    """Let the user choose files, in the window."""
    import webview
    name, endings = server.VIDEOS
    found = webview.windows[0].create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=(f"{name} ({endings.replace(' ', ';')})",))
    return list(found or [])


def main():
    if not shutil.which('ffmpeg'):
        sys.exit('CreatrTools needs ffmpeg. On Windows: winget install ffmpeg. On a Mac: brew install ffmpeg')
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
    server.choose = choose
    threading.Thread(target=s.serve_forever, daemon=True).start()
    webview.create_window('CreatrTools', address, width=760, height=720, min_size=(480, 480))
    webview.start()


if __name__ == '__main__':
    multiprocessing.freeze_support()        # on a Mac, speech starts the app again as a small helper. Without this, that opens a second window
    main()
