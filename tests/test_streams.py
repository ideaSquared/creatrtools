import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from shorts import api, engine, pack

RATE, LONG = engine.RATE, 1500          # seconds: two whole parts and a bit
length = engine.length                  # the real one
SEEN = dict(hud=False, raid=[], lift=1)


def sound(video, at, length):
    """Talking all through, with a second of silence every 100 seconds."""
    t = np.arange(int(at * RATE), int(min(LONG, at + length) * RATE)) / RATE
    return np.where(t % 100 < 1, 0, 0.1).astype(np.float32)


def hear(audio, far):
    return [dict(w=f' word{i}.' if i % 5 == 4 else f' word{i}', s=i, e=i + 0.9, p=1) for i in range(int(len(audio) / RATE))]


class Streams(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.at = Path(temp.name)
        self.video = self.at / 'vod.mp4'; self.video.write_text('v')
        self.kind = mock.Mock(listen='', id='any', exciting=set(), telling={}, find=mock.Mock(return_value=[]), examine=lambda *a: SEEN)
        for thing, name, value in ((engine, 'OUT', self.at / 'shorts'), (engine, 'NAMES', self.at / 'none'), (engine.fixes, 'FILE', self.at / 'fixes.json'), (engine, 'read_audio', sound),
                                   (engine, 'length', lambda video: LONG), (engine, 'listener', mock.Mock(return_value=hear)), (engine.packs, 'load', lambda name: self.kind)):
            patch = mock.patch.object(thing, name, value); patch.start(); self.addCleanup(patch.stop)

    def make(self, **more):
        return engine.make(self.video, **dict(dict(stream=True, say=lambda text: None), **more))

    def test_parts_end_in_silence_and_nothing_is_lost(self):
        seen = []
        folder = self.make(ready=lambda f: seen.append(engine.load(f)['picked']))
        words = engine.read(folder / 'words.json')
        self.assertEqual((len(seen), seen[-1]), (4, LONG))              # three parts, and once more when all is done
        self.assertTrue(all(engine.PART - engine.LATE <= b - a <= engine.PART for a, b in zip([0] + seen, seen[:2])))
        self.assertEqual(len(engine.read(folder / 'analysis.json')['levels']), LONG * 2)
        self.assertEqual([w['s'] for w in words['words']], sorted(w['s'] for w in words['words']))
        self.assertGreater(len(words['words']), LONG - 5)
        self.assertNotIn('upto', words)
        self.assertEqual(engine.listener.call_count, 1)         # the model is loaded once

    def test_a_part_is_cut_where_it_is_quiet(self):
        audio = np.full(600 * RATE, 0.1, np.float32); audio[580 * RATE:582 * RATE] = 0
        self.assertTrue(580 < engine.pause(audio) / RATE < 582)

    def test_the_first_moments_are_there_while_the_rest_is_listened_to_and_do_not_change(self):
        seen = []
        folder = self.make(ready=lambda f: seen.append(engine.load(f)))
        self.assertTrue(seen[0]['going'] and 0 < len(seen[0]['clips']) < len(seen[-1]['clips']))
        done = engine.load(folder)
        self.assertEqual(done['clips'][:len(seen[0]['clips'])], seen[0]['clips'])
        self.assertFalse(done['going'])
        clips = sorted((c['s'], c['e']) for c in done['clips'])
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(clips, clips[1:])))

    def test_it_goes_on_after_being_stopped_and_keeps_the_users_work(self):
        parts = []

        def stop(folder):
            parts.append(folder)
            if len(parts) == 2:
                raise RuntimeError('closed')
        with self.assertRaises(RuntimeError):
            self.make(ready=stop)
        folder = parts[0]
        page = mock.Mock()
        api.post(page, ['api', 'project', 'vod', 'drop'], dict(n=1, dropped=True))
        api.post(page, ['api', 'project', 'vod', 'fix'], dict(wrong='word7', right='seven', always=False))
        before, at = engine.load(folder)['clips'], engine.read(folder / 'words.json')['upto']
        heard = []
        with mock.patch.object(engine, 'read_audio', lambda video, at, length: heard.append(at) or sound(video, at, length)):
            self.make()
        self.assertEqual(heard[0], at)
        done = engine.load(folder)
        self.assertEqual(done['clips'][:len(before)], before)
        words = engine.read(folder / 'words.json')['words']
        self.assertEqual(words[7]['w'].strip(), 'seven')
        with self.assertRaises(ValueError):             # it is done now
            self.make()

    def test_a_raid_end_on_both_sides_of_a_cut_counts_once(self):
        self.kind.find.side_effect = lambda video, a, b: [dict(at=x, kind='death') for x in ([b - 1] if a == 0 else [a + 1])]
        ends = engine.read(self.make() / 'analysis.json')['endings']
        self.assertEqual(len(ends), 2)

    def test_an_edited_video_gets_shorts_only_when_asked(self):
        folder = self.make(stream=False)
        self.assertEqual(engine.load(folder)['clips'], [])
        with mock.patch.object(engine.screen, 'hints', side_effect=lambda video, words, clips, pages: [[] for _ in clips]):
            engine.find(folder, 3, say=lambda text: None)
            engine.find(folder, 2, say=lambda text: None)
        self.assertEqual(len(engine.load(folder)['clips']), 5)

    def test_claudes_picks_keep_their_own_title_and_reason(self):
        folder = self.make(stream=False)
        answer = '{"clips": [{"first": 2, "last": 6, "title": "Its title", "why": "Its reason"}]}'
        with mock.patch.object(engine.screen, 'hints', lambda video, words, clips, pages: [[] for c in clips]):
            engine.find(folder, 3, answer=answer, say=lambda text: None)
        self.assertEqual([(c['title'], c['why']) for c in engine.load(folder)['clips']], [('Its title', 'Its reason')])

    def test_a_whole_stream_is_not_edited_or_exported(self):
        self.make()
        for parts, data in ((['api', 'project', 'vod', '0'], dict(captions=[], mask=True)), (['api', 'export', 'vod'], dict(clips=[0]))):
            with self.assertRaises(ValueError):
                api.post(mock.Mock(), parts, data)

    def test_ticked_shorts_become_one_long_video(self):
        folder = self.make()
        project = engine.load(folder); clips = project['clips']
        with mock.patch.object(api.jobs, 'start') as start:
            api.post(mock.Mock(), ['api', 'export', 'vod'], dict(clips=[2, 1, 3], join=True))
            start.assert_called_once()
            project = engine.load(folder)
            self.assertEqual([c['s'] for c in engine.chosen(project)], sorted(c['s'] for c in clips[:3]))
            key = engine.joined_key(project)
            project['clips'][0]['captions'][0][2] = 'other'; self.assertNotEqual(engine.joined_key(project), key)
            project['clips'].append(dict(clips[0], title='again')); engine.save(folder, project)
            with self.assertRaisesRegex(ValueError, 'some of the same'):
                api.post(mock.Mock(), ['api', 'export', 'vod'], dict(clips=[1, len(project['clips'])], join=True))
        self.make(stream=False, redo=True)
        with self.assertRaises(ValueError):
            api.post(mock.Mock(), ['api', 'export', 'vod'], dict(clips=[0], join=True))

    def test_sound_and_picture_of_a_joined_video_are_as_long(self):
        video, folder = self.at / 'real.mkv', self.at / 'real'; folder.mkdir()
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=320x180:r=30:d=9', '-f', 'lavfi', '-i', 'sine=d=9,aformat=channel_layouts=stereo', '-c:v', 'libx264', '-preset', 'ultrafast', str(video)], check=True)
        (folder / 'words.json').write_text('{"words": []}')
        clip = lambda s, text: dict(s=s, e=s + 3, captions=[[0.5, 2, text]], mask=True, raid=[], menus=[], cut=False)
        with mock.patch.object(engine, 'length', length), mock.patch.object(engine, 'encoder', lambda long: ['-c:v', 'libx264', '-preset', 'ultrafast']):
            engine.render_joined(video, [clip(0, 'oh shit'), clip(5, 'fine')], folder)           # one with a bleep, one without
        said = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=channels,duration', '-of', 'json', str(folder / 'long.mp4')], stdout=subprocess.PIPE).stdout
        picture, sound = json.loads(said)['streams']
        self.assertEqual(sound['channels'], 2)
        self.assertAlmostEqual(float(picture['duration']), 6.5, delta=0.1)
        self.assertAlmostEqual(float(sound['duration']), 6.5, delta=0.1)
        self.assertRegex((folder / 'long.srt').read_text(encoding='utf-8'), r'00:00:03,7\d\d --> 00:00:05,2\d\d\nfine')


if __name__ == '__main__':
    unittest.main()
