import struct, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
from shorts import engine, styles

def measured(path):
    """(family, height of a line, how much of it is below the letters), from the font file, as libass reads them."""
    b = path.read_bytes()
    at = {b[i:i + 4]: struct.unpack('>I', b[i + 8:i + 12])[0] for i in range(12, 12 + 16 * struct.unpack('>H', b[4:6])[0], 16)}
    up, down = struct.unpack('>HH', b[at[b'OS/2'] + 74:at[b'OS/2'] + 78])
    count, start = struct.unpack('>HH', b[at[b'name'] + 2:at[b'name'] + 6])
    names = [struct.unpack('>6H', b[i:i + 12]) for i in range(at[b'name'] + 6, at[b'name'] + 6 + 12 * count, 12)]
    family = next(b[at[b'name'] + start + o:at[b'name'] + start + o + n].decode('utf-16-be') for platform, _, _, what, n, o in names if platform == 3 and what == 1)
    return family, (up + down) / struct.unpack('>H', b[at[b'head'] + 18:at[b'head'] + 20])[0], down / (up + down)


class Styles(unittest.TestCase):
    def test_the_measurements_are_those_of_the_font_files(self):
        self.assertEqual({f['file'] for f in styles.FONTS.values()}, {f.name for f in styles.FOLDER.glob('*.ttf')})
        for f in styles.FONTS.values():
            family, line, low = measured(styles.FOLDER / f['file'])
            self.assertEqual(family, f['family'])
            self.assertAlmostEqual(line, f['line'], 3)
            self.assertAlmostEqual(low, f['low'], 3)

    def test_ffmpeg_uses_the_chosen_font(self):
        with tempfile.TemporaryDirectory() as folder:
            for f in styles.FONTS:
                style = dict(styles.DEFAULT, font=f)
                (Path(folder) / 'a.ass').write_text(styles.filled(engine.LONG_STYLE, style) + 'Dialogue: 0,0:00:00.00,0:00:01.00,Line,0,hi\n', encoding='utf-8')
                said = subprocess.run(['ffmpeg', '-v', 'info', '-f', 'lavfi', '-i', 'color=s=640x360:d=0.1', '-vf', f'ass=a.ass:{styles.fonts()}', '-f', 'null', '-'],
                                      cwd=folder, capture_output=True, text=True).stderr
                self.assertIn('-> ' + Path(styles.FONTS[f]['file']).stem, said)

    def test_colours_and_sizes_reach_the_subtitles_file(self):
        style = dict(styles.DEFAULT, word='#102030', size=1.15)
        top = styles.filled(engine.STYLE, style, margin=400)
        self.assertIn('Style: Now,Barlow Semi Condensed,150.6,&H00FFFFFF,&H00302010,&H00302010,-1,', top)
        self.assertIn('Style: Word,Barlow Semi Condensed,150.6,&H00E8EEEC,&H00070806,', top)

    def test_what_the_page_sends_is_checked(self):
        self.assertEqual(styles.checked(dict(styles.DEFAULT, more=1)), styles.DEFAULT)
        for bad in (dict(font='x'), dict(size=9), dict(text='red'), dict(word='#fff,1,2')):
            with self.assertRaises(ValueError):
                styles.checked(dict(styles.DEFAULT, **bad))

    def test_the_style_is_kept(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(styles.paths, 'DATA', Path(folder) / 'new'):
            self.assertEqual(styles.load(), styles.DEFAULT)
            styles.save(dict(styles.DEFAULT, font='anton'))
            self.assertEqual(styles.load()['font'], 'anton')


if __name__ == '__main__':
    unittest.main()
