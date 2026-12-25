import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from shorts import api, engine, fixes


def said(text):
    return [dict(w=' ' + w, s=i, e=i + 1, p=.4) for i, w in enumerate(text.split())]


class Fixes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.at = Path(temp.name)
        for thing, name, value in ((fixes, 'FILE', self.at / 'fixes.json'), (engine, 'OUT', self.at / 'shorts')):
            patch = mock.patch.object(thing, name, value); patch.start(); self.addCleanup(patch.stop)

    def test_only_whole_words_change_and_capitals_and_marks_stay(self):
        fix = {'scab': 'scav'}
        self.assertEqual(fixes.in_text('Scab! a scab? scabs', fix), 'Scav! a scav? scabs')
        self.assertEqual(fixes.in_text('I got Frostyo', {'Frostyo': 'frosty0'}), 'I got frosty0')       # a name stays as the user wrote it

    def test_a_fix_can_have_more_or_fewer_words_and_keeps_the_time(self):
        got = fixes.in_words(said('that is dar byu. okay'), {'dar byu': 'W', 'okay': 'oh kay then'})
        self.assertEqual([(w['w'], w['s'], w['e']) for w in got[2:]], [(' W.', 2, 4), (' oh', 4, 4.33), (' kay', 4.33, 4.67), (' then', 4.67, 5)])
        self.assertEqual([w['p'] for w in got], [.4, .4, 1, 1, 1, 1])

    def test_remembered_ones_can_be_changed_and_forgotten(self):
        fixes.remember('scab', 'scar'); fixes.remember('Scab', 'scav')
        self.assertEqual(fixes.load(), {'Scab': 'scav'})
        fixes.remember('scab')
        self.assertEqual(fixes.load(), {})
        for bad in (('', 'x'), ('?', 'x'), ('x', ' '), ('a b c d', 'x')):
            with self.assertRaises(ValueError):
                fixes.checked(*bad)

    def test_a_new_video_gets_the_remembered_ones_and_picking_again_does_not_do_them_twice(self):
        fixes.remember('glut', 'bombo glut')
        pack = mock.Mock(listen='', id='any', find=lambda *part: [])
        with mock.patch.object(engine, 'read_audio', return_value=np.zeros(engine.RATE * 2)), mock.patch.object(engine, 'length', return_value=2), mock.patch.object(engine, 'NAMES', self.at / 'none'), \
                mock.patch.object(engine, 'listener', return_value=lambda sound, far: said('me glut')) as heard:
            for _ in range(2):
                words = engine.analyse('v.mp4', self.at, pack, lambda t: None)[0]
                self.assertEqual([w['w'] for w in words], [' me', ' bombo', ' glut'])
        self.assertEqual(heard.call_count, 1)

    def test_one_fix_reaches_the_whole_video_and_every_clip(self):
        folder = engine.OUT / 'v'; folder.mkdir(parents=True)
        (folder / 'words.json').write_text(json.dumps(dict(words=said('going in as a scab to kill'))))
        (folder / 'analysis.json').write_text(json.dumps(dict(levels=[-30.0] * 100)))
        engine.save(folder, dict(video='v.mp4', clips=[dict(s=0, e=9, captions=[[0, 5, 'as a scab']], hints=[])]))
        self.assertIn('scab', [h['word'] for h in engine.whole(folder, engine.load(folder))['hints']])
        page = mock.Mock()
        api.post(page, ['api', 'project', 'v', 'fix'], dict(wrong='scab', right='scav', always=True))
        project = engine.load(folder); long = engine.whole(folder, project)
        self.assertEqual(project['clips'][0]['captions'], [[0, 5, 'as a scav']])
        self.assertIn('scav', ' '.join(c[2] for c in long['captions']))
        self.assertNotIn('scav', [h['word'] for h in long['hints']])
        self.assertEqual(fixes.load(), {'scab': 'scav'})
        self.assertEqual(json.loads((folder / 'words.json').read_text())['raw'][4]['w'], ' scab')       # so that picking again starts from what was heard

    def test_the_user_makes_a_short_and_drops_one(self):
        folder = engine.OUT / 'v'; folder.mkdir(parents=True)
        (folder / 'words.json').write_text(json.dumps(dict(words=[dict(w, p=1) for w in said('one two I killed both of them right here today')])))
        (folder / 'analysis.json').write_text(json.dumps(dict(levels=[-30.0] * 100, endings=[])))
        engine.save(folder, dict(video='v.mp4', pack='any', clips=[dict(s=0, e=9, captions=[], title='First')]))
        page, seen = mock.Mock(), dict(hud=False, raid=[], lift=1)
        with mock.patch.object(engine.packs, 'load', return_value=mock.Mock(examine=lambda *a: seen, telling={})):
            api.post(page, ['api', 'project', 'v', 'short'], dict(start=2, end=8))
            page.reply.assert_called_with(dict(n=2))
            for a, b in ((2, 4), (0, 200), (-1, 8), (40, 60), (float('nan'), 8)):
                with self.assertRaises(ValueError):
                    api.post(page, ['api', 'project', 'v', 'short'], dict(start=a, end=b))
        api.post(page, ['api', 'project', 'v', 'drop'], dict(n=1, dropped=True))
        first, clip = engine.load(folder)['clips']
        self.assertTrue(first['dropped'] and clip['yours'] and not clip['cut'])
        self.assertEqual((clip['s'], clip['e'], clip['title']), (2, 8, 'I killed both of them right'))
        self.assertEqual(' '.join(c[2] for c in clip['captions']), 'I killed both of them right')
        with self.assertRaises(LookupError):
            api.post(page, ['api', 'project', 'v', 'drop'], dict(n=5, dropped=True))


if __name__ == '__main__':
    unittest.main()
