"""python -m unittest discover -s tests"""
import copy, json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
from PIL import Image, ImageDraw

from thumbnails import api, draw


class Thumbnails(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.folder = Path(t.name) / 'one'; self.folder.mkdir(); photos = Path(t.name) / 'photos'; photos.mkdir()
        p = mock.patch.object(draw, 'PHOTOS', photos); p.start(); self.addCleanup(p.stop)
        face = Image.new('RGBA', (400, 400)); ImageDraw.Draw(face).ellipse((60, 60, 340, 380), fill=(230, 150, 80, 255)); face.save(photos / 'face.png'); face.save(photos / 'plain.png')
        (photos / 'face.json').write_text(json.dumps(dict(eyes=[[150, 180], [250, 180]])))
        Image.new('RGB', (640, 360), (90, 120, 60)).save(self.folder / 'back-1.jpg')

    def design(self, versus=False):
        d = api.start(versus); d['sides'][0]['picture'] = 'back-1.jpg'
        return d

    def test_first_designs_are_valid_and_can_be_drawn(self):
        for versus in (False, True):
            d = api.cleaned(self.design(versus), self.folder); picture, boxes = draw.draw(d, self.folder, .25)
            self.assertEqual(picture.size, (480, 270)); self.assertEqual(len(boxes), len(d['items'])); self.assertNotIn(None, boxes)

    def test_first_design_prefers_a_photo_with_eyes(self):
        (draw.PHOTOS / 'plain.png').rename(draw.PHOTOS / 'a.png')
        self.assertEqual(self.design()['items'][0]['photo'], 'face')

    def test_every_item_can_be_drawn_off_the_edge_and_turned(self):
        d = self.design(); d['items'] = [dict(type='photo', photo='plain', x=-400, y=-400, size=80, turn=0, wear=[], ears=True, head=0), dict(type='photo', photo='face', x=1900, y=1000, size=100, turn=170, wear=list(draw.PROPS), ears=True, head=1),
            dict(type='text', say='Hi', x=-300, y=0, size=100, turn=45, colour='#ffffff'), dict(type='tag', say='Hi', x=1900, y=1070, size=60, turn=-90, colour='#b01012'), dict(type='arrow', x=5, y=5, size=300, turn=180, bend=0, colour='#e81e1e')]
        self.assertNotIn(None, draw.draw(api.cleaned(d, self.folder), self.folder, .25)[1])

    def test_preview_matches_the_finished_picture(self):
        d = api.cleaned(self.design(True), self.folder); small = draw.draw(d, self.folder, .5)[1]; full = draw.draw(d, self.folder)[1]
        for a, b in zip(small, full):
            for x, y in zip(a, b): self.assertLess(abs(x - y), 14)

    def test_bad_designs_are_refused(self):
        def bad(change):
            d = copy.deepcopy(self.design()); change(d)
            with self.assertRaises((ValueError, KeyError, TypeError)): api.cleaned(d, self.folder)
        bad(lambda d: d['sides'][0].update(picture='../../secret.jpg')); bad(lambda d: d['items'][0].update(photo='../face')); bad(lambda d: d['items'][1].update(colour='red'))
        bad(lambda d: d['items'][1].update(x=float('nan'))); bad(lambda d: d['items'][1].update(type='script')); bad(lambda d: d['sides'].pop())

    def test_sizes_are_kept_in_range(self):
        d = self.design(); d['items'][0]['size'] = 9999; d['items'][1]['size'] = 0
        d = api.cleaned(d, self.folder); self.assertEqual((d['items'][0]['size'], d['items'][1]['size']), (420, 30))

    def test_names_cannot_leave_the_folder(self):
        for name in ('..', '../x', 'a/b', 'a\\b', '', ' ', 'x.', 'C:x'):
            with self.assertRaises(ValueError): api.usable(name)
        self.assertEqual(api.usable("  Golden  coin, it's on! "), "Golden coin, it's on!")

    def test_side_follows_the_slanted_line(self):
        at = lambda x, y: draw.side_of(dict(x=x, y=y), True)
        self.assertEqual((at(1000, 0), at(1000, 1080), at(300, 500), at(1700, 500)), (0, 1, 0, 1)); self.assertEqual(draw.side_of(dict(x=1700, y=500), False), 0)

    def test_export_is_a_full_size_jpeg_under_the_limit(self):
        api.save(self.folder, api.cleaned(self.design(), self.folder)); f = api.export(self.folder)
        with Image.open(f) as i: self.assertEqual(i.size, (1920, 1080))
        self.assertLessEqual(f.stat().st_size, api.BIGGEST)


if __name__ == '__main__':
    unittest.main()
