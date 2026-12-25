import hashlib, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fetch import fetch


class Fetch(unittest.TestCase):
    def test_a_file_is_kept_only_when_it_is_the_right_one(self):
        with tempfile.TemporaryDirectory() as d:
            source, to = Path(d) / 'source', Path(d) / 'new/model'
            source.write_bytes(b'model')
            with self.assertRaises(RuntimeError):
                fetch(source.as_uri(), to, lambda text: None, 'it', 'wrong')
            self.assertEqual(list(to.parent.iterdir()), [])
            said = []
            fetch(source.as_uri(), to, said.append, 'it', hashlib.sha256(b'model').hexdigest())
            self.assertEqual((to.read_bytes(), said), (b'model', ['Getting it, only this once: 100%']))
            source.unlink()
            fetch(source.as_uri(), to, said.append, 'it')         # there already, so not asked for again


if __name__ == '__main__':
    unittest.main()
