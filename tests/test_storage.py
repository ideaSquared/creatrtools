import contextlib, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import paths
import storage
from shorts import engine


class Move(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.old, self.new = Path(temp.name) / 'home/CreatrTools', Path(temp.name) / 'big/CreatrTools'
        self.new.parent.mkdir(parents=True)
        real = paths.DATA
        for module in storage.USERS:                # the test's own folder instead of the user's
            for name, value in list(vars(module).items()):
                if isinstance(value, Path) and value.is_relative_to(real):
                    patch = mock.patch.object(module, name, self.old / value.relative_to(real)); patch.start(); self.addCleanup(patch.stop)
        env = mock.patch.dict(os.environ); env.start(); self.addCleanup(env.stop); os.environ.pop('CREATRTOOLS_DATA', None)
        self.kept = mock.patch.object(paths, 'keep').start(); self.addCleanup(mock.patch.stopall)
        for f, text in (('models/speech/model.bin', 'x' * 99), ('test-videos/a.mkv', 'video'), ('shorts/A/words.json', '{}'), ('shorts/A/1.mp4', 'short'), ('photos/me.png', 'me')):
            (self.old / f).parent.mkdir(parents=True, exist_ok=True); (self.old / f).write_text(text)
        (self.old / 'shorts/B').mkdir()
        engine.save(self.old / 'shorts/A', dict(video=str(self.old / 'test-videos/a.mkv'), clips=[]))
        engine.save(self.old / 'shorts/B', dict(video='D:/mine/b.mp4', clips=[]))

    def test_everything_moves_and_the_app_goes_on_from_there(self):
        self.assertEqual(storage.checked(self.new.parent), self.new)
        before = {f.relative_to(self.old) for f in storage.files(self.old)}
        self.assertEqual(storage.move(self.new, lambda text: None), 0)
        self.assertEqual({f.relative_to(self.new) for f in storage.files(self.new)}, before)
        self.assertFalse(self.old.exists())
        self.kept.assert_called_once_with(self.new)
        self.assertEqual(engine.OUT, self.new / 'shorts')
        self.assertEqual([Path(engine.load(engine.OUT / p)['video']) for p in 'AB'], [self.new / 'test-videos/a.mkv', Path('D:/mine/b.mp4')])
        missed = [f'{m.__name__}.{k}' for m in list(sys.modules.values()) if str(getattr(m, '__file__', '') or '').startswith(str(paths.ROOT)) and '.venv' not in m.__file__
                  for k, v in vars(m).items() if isinstance(v, Path) and v.is_relative_to(self.old)]
        self.assertEqual(missed, [])

    def test_when_copying_fails_nothing_has_changed(self):
        real, count = storage.shutil.copy2, []

        def full(a, b):
            count.append(a)
            if len(count) == 3:
                raise OSError('No space left')
            return real(a, b)
        before = {f: f.read_bytes() for f in storage.files(self.old)}
        with mock.patch.object(storage.shutil, 'copy2', full), self.assertRaises(OSError):
            storage.move(self.new, lambda text: None)
        self.assertEqual({f: f.read_bytes() for f in storage.files(self.old)}, before)
        self.assertFalse(self.new.exists())
        self.kept.assert_not_called()
        self.assertEqual(engine.OUT, self.old / 'shorts')

    def test_a_file_in_use_is_left_and_counted(self):
        with (self.old / 'test-videos/a.mkv').open('rb'):
            self.assertEqual(storage.move(self.new, lambda text: None), 1)
        self.assertEqual((self.new / 'test-videos/a.mkv').read_text(), 'video')

    def test_bad_places_are_refused(self):
        full = self.new.parent.parent / 'full'; (full / 'CreatrTools').mkdir(parents=True); (full / 'CreatrTools/x').write_text('x')
        for bad in (self.old.parent, self.old, self.old / 'shorts', full, self.new.parent / 'none', 'relative', ''):
            with self.subTest(bad), self.assertRaises(ValueError):
                storage.checked(bad)
        with mock.patch.object(storage.shutil, 'disk_usage', return_value=mock.Mock(free=5)), self.assertRaisesRegex(ValueError, 'space'):
            storage.checked(self.new.parent)


if __name__ == '__main__':
    unittest.main()
