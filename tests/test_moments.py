import sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from shorts import moments


def talk(count, every=5.0):
    """One four-second sentence every five seconds."""
    return [dict(w=f' w{k}' + ('.' if k == 3 else ''), s=i * every + k, e=i * every + k + 1) for i in range(count) for k in range(4)]


class Moments(unittest.TestCase):
    def test_sentences_end_at_a_full_stop_or_a_pause(self):
        words = [dict(w=' Hi.', s=0, e=1), dict(w=' go', s=1.1, e=2), dict(w=' on', s=5, e=6)]
        self.assertEqual([s['text'] for s in moments.sentences(words)], ['Hi.', 'go', 'on'])

    def test_clips_keep_to_length_sentences_and_do_not_overlap(self):
        sents = moments.sentences(talk(60))
        clips = moments.pick(sents, moments.excitement(np.random.default_rng(1).normal(size=600)), 5)
        self.assertEqual(len(clips), 5)
        for c in clips:
            self.assertTrue(moments.SHORTEST <= c['e'] - c['s'] <= moments.LONGEST)
            self.assertIn(c['s'], [s['s'] for s in sents])
            self.assertIn(c['e'], [s['e'] for s in sents])
        ordered = sorted(clips, key=lambda c: c['s'])
        self.assertTrue(all(a['e'] <= b['s'] for a, b in zip(ordered, ordered[1:])))

    def test_the_loud_part_wins(self):
        levels = np.full(600, -30.0); levels[400:410] = -5      # 200 to 205 seconds
        best = moments.pick(moments.sentences(talk(60)), moments.excitement(levels), 1)[0]
        self.assertTrue(best['s'] < 205 and best['e'] > 200)

    def test_captions_break_at_full_stops_and_commas_but_do_not_show_them(self):
        words = [dict(w=w, s=i / 4, e=i / 4 + .25) for i, w in enumerate([' Oh', ' yeah,', ' 10,000.5', ' coins...', ' ...', ' really?'])]
        self.assertEqual([g[2] for g in moments.caption_groups(words, 0, 9)], ['Oh yeah', '10,000.5 coins', 'really?'])

    def test_captions_are_short_and_timed_from_the_clip_start(self):
        groups = moments.caption_groups(talk(4), 5, 9)
        self.assertEqual(groups, [(0, 3, 'w0 w1 w2'), (3, 4, 'w3')])


if __name__ == '__main__':
    unittest.main()
