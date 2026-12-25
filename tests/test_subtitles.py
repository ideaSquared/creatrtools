import subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
import subtitles


def said(text, each=.25):
    return [dict(w=' ' + w, s=i * each, e=(i + 1) * each) for i, w in enumerate(text.split())]


class Lines(unittest.TestCase):
    def cut(self, text):
        return [t for _, _, t in subtitles.lines(said(text))]

    def test_split_where_a_reader_would(self):
        self.assertEqual(self.cut('the most amount of golden coins But the only problem is but fine')[1:3], ['amount of golden coins', 'But the only'])
        self.assertEqual(self.cut('The rules are very simple, all I have to do'), ['The rules', 'are very simple', 'all I have', 'to do'])
        self.assertEqual(self.cut('I killed Labrys bro'), ['I killed Labrys bro'])       # a name is not a new sentence

    def test_full_stops_and_commas_end_a_line_but_do_not_show(self):
        self.assertEqual(self.cut('Oh yeah, 10,000.5 coins... ... really?'), ['Oh yeah', '10,000.5 coins', 'really?'])

    def test_a_line_stays_until_the_next_unless_there_is_a_pause(self):
        words = [dict(w=' one', s=0, e=.5), dict(w=' two.', s=.5, e=1), dict(w=' three', s=1.3, e=2), dict(w=' four', s=9, e=10)]
        self.assertEqual(subtitles.lines(words), [(0, 1.3, 'one two'), (1.3, 2.2, 'three'), (9, 10.2, 'four')])

    def test_none_only_flashes(self):
        words = [dict(w=' come', s=1, e=1), dict(w=' on.', s=1, e=1), dict(w=' Go!', s=1.05, e=2)]
        self.assertEqual(subtitles.lines(words), [(1, 1.3, 'come on'), (1.3, 2.2, 'Go!')])

    def test_swearing_gets_stars_and_ordinary_words_do_not(self):
        self.assertEqual(subtitles.mask('Fucking shit, Scunthorpe cocktail'), 'F*****g s**t, Scunthorpe cocktail')


class File(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def video(self, name, *what):
        subprocess.run(['ffmpeg', '-v', 'error', *what, str(self.folder / name)], check=True)
        return self.folder / name

    def test_the_times_are_as_editors_read_them(self):
        self.assertEqual(subtitles.srt([(0, 1.3, 'one'), (3661.5, 3662.0004, 'two')]),
                         '1\n00:00:00,000 --> 00:00:01,300\none\n\n2\n01:01:01,500 --> 01:01:02,000\ntwo\n')

    def test_it_goes_beside_the_video_and_replaces_nothing(self):
        video = self.folder / 'My.video é.mp4'
        self.assertEqual([subtitles.save(video, t).name for t in 'ab'], ['My.video é.srt', 'My.video é (2).srt'])
        self.assertEqual((self.folder / 'My.video é.srt').read_text(encoding='utf-8'), 'a')
        self.assertEqual(subtitles.save(self.folder / 'b.mp4', 'x\ny').read_bytes(), b'x\r\ny')

    def test_what_cannot_work_is_refused_with_a_reason(self):
        silent = self.video('silent.mp4', '-f', 'lavfi', '-i', 'color=d=1')
        (self.folder / 'text.mp4').write_text('x')
        for video, why in ((silent, 'no sound'), (self.folder / 'text.mp4', 'could not be read'), (self.folder / 'none.mp4', 'no file')):
            with self.subTest(video), self.assertRaisesRegex(ValueError, why):
                subtitles.check(video)

    def test_sound_that_starts_late_keeps_its_place(self):
        video = self.video('late.mkv', '-f', 'lavfi', '-i', 'color=d=4', '-itsoffset', '2', '-f', 'lavfi', '-i', 'sine=d=2')
        loud = np.abs(subtitles.read_audio(video, 0, 600)) > .01
        self.assertAlmostEqual(int(np.argmax(loud)) / subtitles.RATE, 2, delta=.05)
        loud = np.abs(subtitles.read_audio(video, 1, 600)) > .01
        self.assertAlmostEqual(int(np.argmax(loud)) / subtitles.RATE, 1, delta=.05)

    def test_a_long_video_is_heard_in_parts_with_every_second_once(self):
        sound = np.repeat(np.arange(1500) % 7 + 1, subtitles.RATE).astype(np.float32)        # quietest every seventh second
        read = lambda video, at, length: sound[round(at * subtitles.RATE):round((at + length) * subtitles.RATE)]
        heard = []

        def hear(audio, far):
            heard.append(len(audio)); far(1)
            return [dict(w=' x', s=0.5, e=1)]
        texts = []
        with mock.patch.object(subtitles, 'read_audio', read), mock.patch.object(subtitles, 'listener', return_value=hear):
            words = subtitles.transcript('v', 1500, False, texts.append)
        self.assertEqual((len(heard), sum(heard)), (3, len(sound)))
        self.assertEqual([w['s'] for w in words], [.5, heard[0] / subtitles.RATE + .5, sum(heard[:2]) / subtitles.RATE + .5])
        self.assertEqual(texts[0], 'Listening, 0%')


class Speech(unittest.TestCase):
    def test_the_card_is_not_tried_without_its_library(self):        # it would hang once the library is there
        for folders, device in (([], 'cpu'), (['C:/x'], 'cuda')):
            whisper = mock.Mock(); whisper.WhisperModel.return_value.transcribe.return_value = ([], None)
            with mock.patch.dict(sys.modules, faster_whisper=whisper), mock.patch.dict('os.environ'), mock.patch('os.add_dll_directory', create=True), \
                    mock.patch.object(subtitles.downloads, 'speech'), mock.patch.object(subtitles.downloads, 'nvidia_folders', return_value=folders):
                subtitles.listener('', say=lambda text: None)(None)
            self.assertEqual([c.kwargs['device'] for c in whisper.WhisperModel.call_args_list], [device])


if __name__ == '__main__':
    unittest.main()
