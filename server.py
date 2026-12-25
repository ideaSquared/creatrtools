"""The local server behind the window. Only this computer can reach it."""
import json, mimetypes, re, subprocess, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import paths
import quiet
import shorts.api
import storage
import thumbnails.api

TOOLS = {'shorts': shorts.api, 'thumbnails': thumbnails.api}
PAGES = {'': 'home.html', 'shorts': 'shorts.html', 'thumbnails': 'thumbnails.html'}
KINDS = {'video': ('Videos', '*.mp4 *.mkv *.mov *.webm')}
LARGEST = 60 << 20              # the biggest upload: a photo


def choose_folder():
    """The same for a folder."""
    ask = ('import json, tkinter, tkinter.filedialog as d; t = tkinter.Tk(); t.withdraw(); t.attributes("-topmost", True); '
           'f = d.askdirectory(parent=t, mustexist=True); print(json.dumps([f] if f else []))')
    return json.loads(quiet.run([sys.executable, '-c', ask], check=True, stdout=subprocess.PIPE, text=True).stdout)


def choose(kind, several):
    """Let the user choose files. This is for the browser. main.py puts the window's own in its place."""
    ask = ('import json, sys, tkinter, tkinter.filedialog as d; t = tkinter.Tk(); t.withdraw(); t.attributes("-topmost", True); '
           'f = (d.askopenfilenames if sys.argv[3] else d.askopenfilename)(parent=t, filetypes=[sys.argv[1:3]]); '
           'print(json.dumps(list(f) if sys.argv[3] else [f] if f else []))')
    return json.loads(quiet.run([sys.executable, '-c', ask, *KINDS[kind], 'several' if several else ''], check=True, stdout=subprocess.PIPE, text=True).stdout)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def reply(self, body, code=200, kind='application/json'):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'max-age=3600' if kind == 'image/jpeg' else 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def handle_safely(self, action):
        port = self.server.server_port
        if self.headers.get('Host') not in (f'127.0.0.1:{port}', f'localhost:{port}'):      # stops other websites reaching the app through the browser
            return self.reply(dict(error='Wrong host'), 403)
        try:
            action([unquote(p) for p in self.path.split('?')[0].strip('/').split('/')])
        except LookupError as e:
            self.reply(dict(error=str(e)), 404)
        except (ValueError, TypeError) as e:
            self.reply(dict(error=str(e)), 400)
        except subprocess.CalledProcessError:
            self.reply(dict(error='ffmpeg could not read the video. Nothing was changed.'), 500)
        except ConnectionError:
            pass                                        # the browser stopped loading a video

    def do_GET(self):
        self.handle_safely(self.get)

    def do_POST(self):
        self.handle_safely(self.post)

    def get(self, parts):
        if len(parts) == 1 and parts[0] in PAGES:
            self.reply((paths.ROOT / 'web' / PAGES[parts[0]]).read_bytes(), kind='text/html; charset=utf-8')
        elif parts[0] == 'web' and re.fullmatch(r'(fonts/)?[\w-]+\.(css|js|svg|woff2)', '/'.join(parts[1:])):
            f = paths.ROOT / 'web' / '/'.join(parts[1:])
            if not f.exists():
                raise LookupError('Not found')
            self.reply(f.read_bytes(), kind={'.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml', '.woff2': 'font/woff2'}[f.suffix])
        elif parts == ['folder']:
            self.reply(storage.where())
        elif parts[0] in TOOLS:
            TOOLS[parts[0]].get(self, parts[1:])
        else:
            raise LookupError('Not found')

    def post(self, parts):
        size = int(self.headers.get('Content-Length', 0))
        if size > LARGEST:
            self.close_connection = True
            raise ValueError('That file is too big')
        body, kind = self.rfile.read(size), self.headers.get('Content-Type')
        if kind not in ('application/json', 'application/octet-stream'):        # other sites cannot send these without permission
            raise ValueError('Send JSON or a file')
        if parts == ['choose']:
            data = json.loads(body)
            return self.reply(choose_folder() if data['kind'] == 'folder' else choose(data['kind'], bool(data['several'])))
        if parts == ['folder']:
            storage.start(json.loads(body)['folder'])
            return self.reply({})
        if parts[0] not in TOOLS:
            raise LookupError('Not found')
        TOOLS[parts[0]].post(self, parts[1:], json.loads(body) if kind == 'application/json' else body)

    def send_video(self, path):
        """Send the part the browser asks for, which is how it skips around a video."""
        path = Path(path)
        if not path.exists():
            raise LookupError(f'The video is no longer at {path}')
        with path.open('rb') as f:
            size = f.seek(0, 2)
            m = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range', ''))
            start = int(m[1]) if m else 0
            end = min(int(m[2]), size - 1) if m and m[2] else size - 1
            if start > end:
                return self.reply(dict(error='Bad range'), 416)
            self.send_response(206 if m else 200)
            self.send_header('Content-Type', mimetypes.guess_type(path.name)[0] or 'video/mp4')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(end - start + 1))
            if m:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            f.seek(start)
            left = end - start + 1
            while left and (block := f.read(min(left, 1 << 18))):
                self.wfile.write(block)
                left -= len(block)


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):        # the browser drops a video's connection when the user skips in it
            super().handle_error(request, client_address)


def serve(port=0):
    """A server on the given port, or on any free one."""
    return Server(('127.0.0.1', port), Handler)
