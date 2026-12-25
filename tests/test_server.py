import contextlib, io, socket, struct, sys, threading, time, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import server


class Dropped(unittest.TestCase):
    def said(self):
        """What the server prints when a browser drops its connection."""
        with contextlib.redirect_stderr(io.StringIO()) as out, server.serve() as s:
            threading.Thread(target=s.serve_forever, daemon=True).start()
            with socket.create_connection(s.server_address) as c:
                time.sleep(0.2)
                c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('hh' if sys.platform == 'win32' else 'ii', 1, 0))       # closes at once, as an error
            time.sleep(0.3)
            s.shutdown()
        return out.getvalue()

    def test_a_dropped_connection_is_not_printed_but_a_real_error_is(self):
        self.assertEqual(self.said(), '')
        with mock.patch.object(server.Handler, 'handle', side_effect=KeyError('real')):
            self.assertIn("KeyError: 'real'", self.said())


if __name__ == '__main__':
    unittest.main()
