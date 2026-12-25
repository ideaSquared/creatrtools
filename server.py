"""The local server behind the window. Only this computer can reach it."""
import json, re, subprocess, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import unquote

import downloads
import jobs
import paths
import quiet
import subtitles

VIDEOS = ('Videos', '*.mp4 *.mov *.mkv *.webm *.m4v *.avi')
LARGEST = 1 << 20               # far more than the page ever sends: videos are read from where they are


def choose():
    """Let the user choose files. This is for the browser. main.py puts the window's own in its place."""
    ask = ('import json, sys, tkinter, tkinter.filedialog as d; t = tkinter.Tk(); t.withdraw(); t.attributes("-topmost", True); '
           'f = d.askopenfilenames(parent=t, filetypes=[sys.argv[1:3]]); print(json.dumps(list(f)))')
    return json.loads(quiet.run([sys.executable, '-c', ask, *VIDEOS], check=True, stdout=subprocess.PIPE, text=True).stdout)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def reply(self, body, code=200, kind='application/json'):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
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
            self.reply(dict(error='ffmpeg could not read the video'), 500)
        except ConnectionError:
            pass                                        # the page was closed

    def do_GET(self):
        self.handle_safely(self.get)

    def do_POST(self):
        self.handle_safely(self.post)

    def get(self, parts):
        if parts == ['']:
            self.reply((paths.ROOT / 'web/index.html').read_bytes(), kind='text/html; charset=utf-8')
        elif parts[0] == 'web' and re.fullmatch(r'(fonts/)?[\w-]+\.(css|svg|woff2)', '/'.join(parts[1:])):
            f = paths.ROOT / 'web' / '/'.join(parts[1:])
            if not f.exists():
                raise LookupError('Not found')
            self.reply(f.read_bytes(), kind={'.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2'}[f.suffix])
        elif parts == ['queue']:
            self.reply(jobs.items)
        elif parts == ['setup']:
            self.reply(dict(card=downloads.card(), nvidia=bool(downloads.nvidia_folders())))
        else:
            raise LookupError('Not found')

    def post(self, parts):
        size = int(self.headers.get('Content-Length', 0))
        if size > LARGEST:
            self.close_connection = True
            raise ValueError('That is too big')
        body = self.rfile.read(size)
        if self.headers.get('Content-Type') != 'application/json':        # other sites cannot send this without permission
            raise ValueError('Send JSON')
        data = json.loads(body)
        if parts == ['choose']:
            return self.reply(choose())
        if parts == ['make']:
            video, faster, hide = Path(data['video']), bool(data['faster']), bool(data['hide'])
            subtitles.check(video)
            jobs.start(video.name, lambda say: subtitles.make(video, faster, hide, say))
        elif parts == ['nvidia']:
            jobs.start("Nvidia's library", downloads.nvidia)
        elif parts == ['remove']:
            jobs.remove(data['id'])
        elif parts == ['show']:
            made = next((i['file'] for i in jobs.items if i['id'] == data['id']), '')
            if not Path(made).is_file():
                raise LookupError('The file is not there any more')
            if paths.MAC:
                quiet.run(['open', '-R', made], check=True)
            else:
                import explorer
                explorer.show(made)
        else:
            raise LookupError('Not found')
        self.reply({})


class Server(ThreadingHTTPServer):
    def server_bind(self):
        """Without looking up this computer's name, as Python does: a Mac then asks the user to let the app look for devices on their network."""
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):        # the page was closed or loaded again
            super().handle_error(request, client_address)


def serve(port=0):
    """A server on the given port, or on any free one."""
    return Server(('127.0.0.1', port), Handler)
