import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from shorts import api as app, claude_pick, engine as shorts, look, moments, pack, screen, titles
from shorts.packs.tarkov import code as tarkov

CLIP = dict(s=10, e=20, captions=[], layout='auto', brighten=True, mask=True, raid=[[0, 4]], hud=True, lift=0.6)
EDIT = dict(card=True, cut=True, title='New name', start=0, end=10, captions=[], layout='fill', brighten=False, mask=False)


class Edits(unittest.TestCase):
    def test_edits_are_tidied_sorted_and_empty_ones_dropped(self):
        got = app.cleaned(dict(EDIT, captions=[[5, 6, ' two  words '], [1, 2, 'first'], [7, 8, ' ']]), CLIP)
        self.assertEqual(got['captions'], [[1, 2, 'first'], [5, 6, 'two words']])
        self.assertEqual((got['layout'], got['s']), ('fill', 10))

    def test_bad_times_and_layouts_are_refused(self):
        for bad in (dict(captions=[[2, 1, 'x']]), dict(captions=[[1, 99, 'x']]), dict(captions=[[float('nan'), 2, 'x']]), dict(layout='x'), dict(layout='square'),
                    dict(end=1), dict(end=500), dict(start=float('nan'))):
            with self.assertRaises(ValueError):
                app.cleaned(dict(EDIT, **bad), CLIP)

    def test_words_the_speech_model_censored_are_bleeped_too(self):
        clip = dict(s=0, mask=True, captions=[[0, 1, 'no f***ing way'], [1, 2, 'F***'], [2, 3, 'five * two']])
        self.assertEqual([len(shorts.bleeps(dict(clip, captions=[c]), ())) for c in clip['captions']], [1, 1, 0])
        self.assertEqual(shorts.mask('no f***ing way'), 'no f*****g way')

    def test_videos_that_cannot_work_are_refused_with_a_reason(self):
        def streams(wide, high, sound=True, turned=0):
            picture = dict(codec_type='video', width=wide, height=high, side_data_list=[dict(rotation=turned)])
            return mock.Mock(stdout=json.dumps(dict(streams=[picture] + [dict(codec_type='audio')] * sound)))
        for found, reason in ((streams(1920, 1080, sound=False), 'no sound'), (streams(608, 1080), 'upright'), (streams(1920, 1080, turned=-90), 'upright'),
                              (mock.Mock(stdout='{}'), 'could not be read')):
            with mock.patch.object(shorts.quiet, 'run', return_value=found), self.assertRaisesRegex(ValueError, reason):
                shorts.check('a.mp4')
        with mock.patch.object(shorts.quiet, 'run', return_value=streams(1920, 1080)):
            shorts.check('a.mkv')

    def test_only_listed_videos_open(self):
        with self.assertRaises(LookupError):
            app.folder_of('../tests')


class Bleeps(unittest.TestCase):
    def test_swearing_is_bleeped_where_it_is_said(self):
        words = [dict(w=w, s=11 + i, e=11.8 + i) for i, w in enumerate((' oh', ' fuck', ' no'))]
        clip = dict(CLIP, captions=[[1, 3.8, 'oh fuck no'], [5, 6, 'fine']])
        self.assertEqual(shorts.bleeps(clip, words), [[1.94, 3.06]])
        self.assertIn("between(t,1.94,3.06)", shorts.bleeped(clip, words))
        for clean in (dict(clip, mask=False), dict(clip, captions=[[1, 3.8, 'oh duck no']])):
            self.assertEqual(shorts.bleeps(clean, words), [])


class Whole(unittest.TestCase):
    def test_subtitles_come_from_the_transcript_until_they_are_edited(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / 'words.json').write_text(json.dumps(dict(words=[dict(w=' hi', s=1, e=1.5)])))
            (folder / 'analysis.json').write_text(json.dumps(dict(levels=[0] * 20)))
            fresh = shorts.whole(folder, dict(clips=[]))
            self.assertEqual((fresh['captions'], fresh['e'], fresh['mask']), ([[1, 1.7, 'hi']], 10, True))
            edited = shorts.whole(folder, dict(whole=dict(captions=[], mask=False)))
            self.assertEqual((edited['captions'], edited['mask']), ([], False))
            self.assertNotEqual(shorts.whole_key(fresh), shorts.whole_key(edited))


class Export(unittest.TestCase):
    def test_key_changes_with_what_shows_and_nothing_else(self):
        self.assertEqual(shorts.key(CLIP), shorts.key(dict(CLIP, hints=[1], why='x')))
        self.assertNotEqual(shorts.key(CLIP), shorts.key(dict(CLIP, captions=[[0, 1, 'x']])))


class Look(unittest.TestCase):
    def test_swearing_is_masked_and_ordinary_words_are_not(self):
        self.assertEqual(shorts.mask('no Fucking way, shit'), 'no F*****g way, s**t')
        self.assertEqual(shorts.mask('class cocktail assassin pass'), 'class c******l assassin pass'.replace('c******l', 'cocktail'))

    def test_raids_are_found_by_the_hotbar(self):
        pictures = np.zeros((20, look.H, look.W))
        pictures[:, 0:8, 60:90] = 200          # something bright there that is not the hotbar
        pictures[10:, 0:8, 48:122] = look.SLOTS
        self.assertEqual(look.spans(look.in_raid(pictures)), [[2.0, 4.0]])

    def test_any_chosen_slot_counts_as_a_raid(self):
        pictures = np.zeros((6, look.H, look.W))
        pictures[:, 0:8, 48:122] = look.bars()[:, None]
        self.assertTrue(look.hotbar(pictures).all())

    def test_a_clip_of_only_menus_is_shown_whole(self):
        self.assertEqual(shorts.picture(dict(CLIP, raid=[])), shorts.picture(dict(CLIP, layout='whole')))

    def test_dark_is_lifted_and_bright_left_alone(self):
        self.assertLess(look.lift(np.full((3, 9, 16), 12.0)), 0.7)
        self.assertEqual(look.lift(np.full((3, 9, 16), 120.0)), 1)

    def test_layout_choice_reaches_ffmpeg(self):
        self.assertIn('between(t,0,4)', shorts.picture(CLIP))
        self.assertNotIn('[menu]', shorts.picture(dict(CLIP, raid=[[0, 10.2]])))        # all raid: the menu view is not built
        self.assertNotIn('[play]', shorts.picture(dict(CLIP, layout='whole')))
        self.assertNotIn('overlay', shorts.picture(dict(CLIP, layout='fill')))

    def test_other_games_get_a_square_without_tarkovs_hud(self):
        self.assertIn('tmedian', shorts.picture(CLIP))
        self.assertNotIn('tmedian', shorts.picture(dict(CLIP, hud=False)))


class Trim(unittest.TestCase):
    WORDS = [dict(w=f' w{i}', s=i, e=i + .5) for i in range(40)]

    def trim(self, start, end):
        clip = dict(CLIP, captions=[[0, .5, 'mine'], [5, 5.5, 'edited'], [9, 9.5, 'last']], hints=[dict(at=5, word='edited', seen=[])])
        with mock.patch.object(look, 'plain', return_value={}):
            return shorts.trim('v', clip, start, end, self.WORDS, pack.load('any'))

    def test_shorter_keeps_edited_captions_on_their_words(self):
        got = self.trim(2, 8)
        self.assertEqual((got['s'], got['e'], got['captions'], got['hints'][0]['at']), (12, 18, [[3, 3.5, 'edited']], 3))

    def test_longer_adds_captions_from_the_transcript(self):
        got = self.trim(-2, 12)
        self.assertEqual((got['s'], got['e']), (8, 22))
        self.assertEqual([c[2] for c in got['captions']], ['w8', 'w9', 'mine', 'edited', 'last', 'w20', 'w21'])


class Spoken(unittest.TestCase):
    WORDS = [dict(w=' a', s=11, e=11.2), dict(w=' bit', s=11.9, e=12)]

    def test_words_light_up_when_said(self):
        self.assertEqual(shorts.spoken((1, 2, 'a bit'), 10, self.WORDS), [1, 1.9000000000000004])

    def test_an_edited_caption_shares_out_its_time(self):
        self.assertEqual(shorts.spoken((1, 2, 'a a a a'), 10, self.WORDS), [1, 1.25, 1.5, 1.75])


class Card(unittest.TestCase):
    CLIP = dict(CLIP, card=True, ended=dict(kind='death', at=CLIP['s'] + 4))

    def test_it_comes_in_when_the_raid_ends(self):
        self.assertEqual(shorts.card(self.CLIP), ('death', 4))

    def test_no_card_when_off_or_trimmed_away(self):
        self.assertIsNone(shorts.card(dict(self.CLIP, card=False)))
        self.assertIsNone(shorts.card(dict(self.CLIP, e=CLIP['s'] + 3)))
        self.assertIsNone(shorts.card(CLIP))


class Menus(unittest.TestCase):
    RAID = dict(CLIP, s=100, e=150, raid=[[0, 10], [38, 50]], ended=dict(kind='death', at=117), card=True, cut=True)

    def test_long_menus_go_but_the_reaction_and_the_card_stay(self):
        self.assertEqual(shorts.menus(self.RAID, []), [[11, 17], [19.4, 38]])

    def test_a_word_is_finished_before_a_cut(self):
        said = [dict(w=' oh', s=110.8, e=111.5)]
        self.assertEqual(shorts.menus(self.RAID, said), [[11.6, 17], [19.4, 38]])

    def test_little_play_or_all_play_is_left_alone(self):
        self.assertEqual(shorts.menus(dict(self.RAID, raid=[[1, 3]], ended=None), []), [])
        self.assertEqual(shorts.menus(dict(self.RAID, raid=[[0, 51]], ended=None), []), [])
        self.assertEqual(shorts.menus(dict(self.RAID, raid=[], ended=None), []), [])

    def test_what_is_kept(self):
        clip = dict(self.RAID, menus=[[0, 8], [20, 50]])
        self.assertEqual(shorts.kept(clip, 50.25), [[8, 20]])
        self.assertEqual(shorts.kept(dict(clip, cut=False), 50.25), [[0, 50.25]])
        self.assertNotEqual(shorts.key(clip), shorts.key(dict(clip, cut=False)))


class Speech(unittest.TestCase):
    def test_the_card_is_not_tried_without_its_library(self):        # it would hang once the library is there
        for folders, device in ([], 'cpu'), (['C:/nvidia'], 'cuda'):
            whisper = mock.MagicMock()
            whisper.WhisperModel.return_value.transcribe.return_value = [[]]
            with mock.patch.dict(sys.modules, faster_whisper=whisper), mock.patch.dict('os.environ'), mock.patch('os.add_dll_directory'), \
                    mock.patch.object(shorts.downloads, 'speech'), mock.patch.object(shorts.downloads, 'nvidia_folders', return_value=folders):
                shorts.listener('', say=lambda text: None)(None)
            self.assertEqual([c.kwargs['device'] for c in whisper.WhisperModel.call_args_list], [device])


class Title(unittest.TestCase):
    def words(self, text):
        return [dict(w=' ' + w, s=i * .3, e=i * .3 + .3, p=1) for i, w in enumerate(text.split())]

    def test_the_line_that_tells_most_wins(self):
        said = self.words('oh my god, bro, I killed both of them. okay so like yeah, what is this')
        self.assertEqual(titles.title(said, 'death'), 'Died: I killed both of them')

    def test_nothing_said(self):
        said = [dict(w=' ' + w, s=i, e=i + 1) for i, w in enumerate("I'm gonna have to push him No that was bad".split())]
        self.assertEqual(titles.title(said, common={'no'}), "I'm gonna have to push him")
        self.assertEqual((titles.title([], 'extraction'), titles.title([])), ('Extracted', 'Untitled'))

    def test_an_empty_title_keeps_the_old_one(self):
        self.assertEqual(app.cleaned(dict(EDIT, title=' '), dict(CLIP, title='Old'))['title'], 'Old')
        self.assertEqual(app.cleaned(EDIT, dict(CLIP, title='Old'))['title'], 'New name')


class Packs(unittest.TestCase):
    def test_raids_stop_before_a_menu_can_show(self):
        self.assertEqual(tarkov.inside([[0, 5], [6, 6.8], [8, 10.2]], 10), [[0, 4.8], [8.2, 10.2]])

    def test_every_pack_loads(self):
        for name in pack.every():
            p = pack.load(name)
            self.assertTrue(callable(p.find) and callable(p.examine))
        self.assertRaises(LookupError, pack.load, '../any')

    def test_any_video_looks_for_nothing(self):
        p = pack.load('any')
        self.assertEqual((p.find('v', 0, 9), p.examine('v', 0, 10)['hud']), ([], False))


class Endings(unittest.TestCase):
    def test_outcome_is_read_from_the_end_screen(self):
        self.assertEqual(tarkov.outcome(['RAID', 'ENDED', 'Killed', 'Action']), 'death')
        self.assertEqual(tarkov.outcome(['RAID', 'ENDED', 'Survived']), 'extraction')
        self.assertEqual(tarkov.outcome(['YOUR', 'KILL', 'LIST', 'Killed', 'Action']), '')

    def test_a_clip_must_hold_the_build_up_and_the_end(self):
        ends = [dict(at=100, kind='death')]
        self.assertEqual([moments.ending(a, b, ends) for a, b in ((70, 105), (95, 130), (40, 90))], ['death', '', ''])


class Screen(unittest.TestCase):
    def test_a_misheard_name_finds_its_spelling_on_screen(self):
        seen = screen.names_in('BaccoonTTV_ killed CatzerelaTTV') + ['Killed', 'Flea']
        self.assertEqual(screen.best_match(' katsarella', seen), 'Catzerela')
        self.assertEqual(screen.names_in('BaccoonTTV_CatzerelaTTV'), ['Baccoon', 'Catzerela'])
        self.assertEqual(screen.best_match(' racoon', seen), 'Baccoon')

    def test_player_names_are_offered_by_their_middle_capital(self):
        self.assertEqual(screen.players(['Killed', 'USEC', 'CoolestJonasDIH', 'CoolestJonasDIH']), ['CoolestJonasDIH'])

    def test_unrelated_or_already_right_words_get_nothing(self):
        self.assertEqual(screen.best_match('really', ['Labyrinth', 'Therapist']), '')
        self.assertEqual(screen.best_match('therapist', ['Therapist', 'Therapists']), '')


class Claude(unittest.TestCase):
    def test_a_pasted_answer(self):
        sents = [dict(s=i * 10, e=i * 10 + 9, text=str(i)) for i in range(10)]
        self.assertIn('9 [90-99s] 9', claude_pick.to_paste(sents, 3))
        good = '{"clips": [{"first": 0, "last": 2, "title": "t", "why": "w"}]}'
        for answer in (good, f'Here you go:\n```json\n{good}\n```\nEnjoy!'):
            self.assertEqual([(c['s'], c['e'], c['title']) for c in claude_pick.pasted(sents, 3, answer)], [(0, 29, 't')])
        for bad in ('', 'Sorry, no.', '{"clips": [{"first": 0}]}', '{"clips": []}', good.replace('2', '99')):
            with self.assertRaises(SystemExit):
                claude_pick.pasted(sents, 3, bad)

    def test_unusable_picks_are_dropped(self):
        sents = [dict(s=i * 10, e=i * 10 + 9, text=str(i)) for i in range(10)]
        p = lambda a, b: dict(first=a, last=b, title='t', why='w')
        self.assertEqual([(c['s'], c['e']) for c in claude_pick.usable(sents, [p(0, 2), p(1, 3), p(5, 5), p(8, 99), p(6, 8)])], [(0, 29), (60, 89)])


if __name__ == '__main__':
    unittest.main()
