"""What the Shorts page can ask for. Nothing is rendered until it is exported."""
import functools, json, os, re, subprocess, sys, threading
from pathlib import Path

import jobs
import paths
from shorts import claude_pick, downloads, engine, fixes, look, moments, pack, styles

QUEUE = paths.ROOT / 'render-queue.txt'             # optional, not in Git: the path of a script that shares this computer's renders
drawing = threading.Lock()              # one thumbnail at a time
asked = {}                              # job number: the prompt made for the user's own Claude, and for which video and how many shorts


def projects():
    return sorted(p.parent.name for p in engine.OUT.glob('*/clips.json') if isinstance(engine.load(p.parent), dict))


def folder_of(name):
    if name not in projects():
        raise LookupError('No such video')
    return engine.OUT / name


def cleaned(edit, clip):
    """The clip with the user's changes, or ValueError saying what is wrong."""
    captions = cleaned_captions(edit, clip['e'] - clip['s'] + 0.25)
    if edit['layout'] not in ('auto', 'fill', 'whole'):
        raise ValueError('Unknown layout')
    start, end = float(edit['start']), float(edit['end'])
    if not 3 <= end - start <= 180:
        raise ValueError('A clip must be 3 to 180 seconds long')
    title = ' '.join(str(edit['title']).split())[:100] or clip['title']         # 100 is YouTube's limit
    return dict(clip, title=title, captions=captions, layout=edit['layout'], brighten=bool(edit['brighten']), mask=bool(edit['mask']), card=bool(edit['card']), cut=bool(edit['cut']))


def cleaned_captions(edit, length):
    captions = []
    for a, b, text in edit['captions']:
        a, b, text = float(a), float(b), ' '.join(str(text).split())
        if not 0 <= a < b <= length + 0.01:
            raise ValueError(f'"{text}": the start must come before the end, inside the {length:.1f} second clip')
        if text:
            captions.append([round(a, 2), round(b, 2), text])
    return sorted(captions)


@functools.lru_cache(200)
def thumbnail(name, n, key):
    """key is only there to make a new one when the clip's look changes."""
    folder, clip = clip_of(name, n)
    return (engine.thumbnail if n else engine.whole_thumbnail)(engine.load(folder)['video'], clip)


def export(folder, numbers):
    """Render clips one by one, at low priority so that the computer stays quick. With render-queue.txt, each waits for its turn."""
    queue = [sys.executable, QUEUE.read_text(encoding='utf-8').strip()] if QUEUE.exists() else []
    for i, n in enumerate(numbers, 1):
        which = (f'clip {n}' if n else 'the long video') + f' ({i} of {len(numbers)})'
        jobs.tell(text=f'Exporting {which}')
        project = engine.load(folder)
        clips = engine.chosen(project) if not n and project.get('stream') else [clip_of(folder.name, n)[1]]
        minutes = max(1, round(sum(c['e'] - c['s'] for c in clips) / (60 if n else 240)))        # a short takes about its own length, a long video a quarter
        turn = [*queue, '-n', f'Short {n}' if n else 'Long video with subtitles', '-m', str(minutes)] if queue else []
        program = [sys.executable] if paths.INSTALLED else [sys.executable, '-u', '-m', 'shorts.engine']         # main.py passes --export on
        p = subprocess.Popen([*turn, *program, str(folder), '--export', str(n)],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', cwd=paths.ROOT,
                             creationflags=getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        said = ''
        for line in p.stdout:
            said = line.strip() or said
            waiting = said.startswith('render.py: waiting')
            jobs.tell(text=f'Waiting for another render before {which}' if waiting else f'Exporting {which}' + (f', {said}' if said.endswith('%') else ''))
        if p.wait():
            raise RuntimeError(f'Could not export {which}: ' + ('ffmpeg could not make it' if 'non-zero exit status' in said else said))


def clip_of(name, n):
    """(folder, clip) or LookupError. 0 is the whole video."""
    folder, n = folder_of(name), int(n)
    project = engine.load(folder)
    if not 0 <= n <= len(project['clips']):
        raise LookupError('No such clip')
    return folder, project['clips'][n - 1] if n else engine.whole(folder, project)


def get(page, parts):
    if len(parts) == 2 and parts[0] == 'art' and re.fullmatch(r'[a-z-]+\.png', parts[1]):
        page.reply((engine.HERE / 'art' / parts[1]).read_bytes(), kind='image/png')
    elif parts == ['api', 'packs']:
        page.reply([dict(id=k, name=p['name'], about=p['about']) for k, p in pack.every().items()])
    elif parts == ['api', 'setup']:
        page.reply(dict(card=downloads.card(), nvidia=bool(downloads.nvidia_folders()), claude=bool(claude_pick.key())))
    elif len(parts) == 3 and parts[:2] == ['api', 'prompt']:
        page.reply(dict(text=asked[int(parts[2])]['text']))
    elif parts == ['api', 'projects']:
        page.reply(projects())
    elif parts == ['api', 'fixes']:
        page.reply(fixes.load())
    elif parts == ['api', 'queue']:
        page.reply([i for i in jobs.items if i['tool'] == 'shorts'])
    elif len(parts) == 3 and parts[:2] == ['api', 'project']:
        folder = folder_of(parts[2])
        project, done = engine.load(folder), engine.exports(folder)
        long = engine.whole(folder, project)
        words = json.loads((folder / 'words.json').read_text(encoding='utf-8'))['words']
        keys = [engine.joined_key(project) if project.get('stream') else engine.whole_key(long), *map(engine.key, project['clips'])]
        page.reply(dict(clips=project['clips'], whole=long, stream=bool(project.get('stream')), going=bool(project.get('going')), joined=project.get('joined', []), count=project.get('count'), upto=len(json.loads((folder / 'analysis.json').read_text(encoding='utf-8'))['levels']) * moments.STEP, folder=str(folder), words=[[w['s'], w['e']] for w in words], exported={
            n: done[str(n)] == k for n, k in enumerate(keys) if str(n) in done}))
    elif parts == ['api', 'layout']:
        page.reply(dict(hud=look.HUD, hudBottom=look.HUD_BOTTOM, hudArea=look.HUD_AREA, gameTop=engine.GAME_TOP, game=engine.GAME, hudTop=engine.HUD_TOP,
                        hudGame=engine.HUD_GAME, squareTop=engine.SQUARE_TOP, cardTime=engine.CARD_TIME, cardMargin=engine.CARD_MARGIN,
                        swears=engine.SWEARS.pattern, look=engine.LOOK, fonts=styles.FONTS, style=styles.load(), plain=styles.DEFAULT))
    elif len(parts) == 3 and parts[0] == 'thumb':
        folder, clip = clip_of(*parts[1:])
        with drawing:
            page.reply(thumbnail(parts[1], int(parts[2]), engine.key(clip) if int(parts[2]) else ''), kind='image/jpeg')
    elif len(parts) == 3 and parts[0] == 'end':
        folder, clip = clip_of(*parts[1:])
        if not clip.get('ended'):
            raise LookupError('No raid ends in that clip')
        with drawing:
            page.reply(engine.still(folder, clip).read_bytes(), kind='image/png')
    elif len(parts) == 2 and parts[0] == 'source':
        page.send_video(engine.load(folder_of(parts[1]))['video'])
    else:
        raise LookupError('Not found')


def say(text):
    jobs.tell(text=text)


def add(data, name=''):
    """Put a video in the queue. name is its project's, if it was started before."""
    video = Path(str(data['video']))
    if not video.is_file():
        raise ValueError(f'There is no video at {video}')
    stream, count, redo, faster, kind = bool(data['stream']), min(max(int(data['count']), 1), 30), bool(data['redo']), bool(data['faster']), str(data['pack'])
    pack.load(kind)                 # refuse an unknown one, or a video that is done, now
    engine.home(video, redo)
    engine.check(video)

    def ready(folder):              # upto tells the page when to look again
        jobs.tell(project=folder.name, upto=engine.load(folder)['picked'])

    def make():
        jobs.tell(project=engine.make(video, stream, count, redo, say, kind, faster, ready).name)
    jobs.start('shorts', name, make, 'make', video.name)


def find(name, count, picker='', answer=''):
    """Look for more shorts in a video. With the user's own Claude it goes in the queue twice: for the prompt, and again with the answer."""
    if engine.load(folder_of(name)).get('going'):
        raise ValueError('Wait until all of the stream has been listened to')

    def ask():
        sents = engine.to_find(engine.OUT / name)[2]
        asked[jobs.here.item['id']] = dict(text=claude_pick.to_paste(sents, count), sents=sents, project=name, count=count)
    jobs.start('shorts', name, *((ask, 'prompt') if picker == 'paste' else (lambda: engine.find(engine.OUT / name, count, picker == 'key', answer, say), 'find')), name)


def post(page, parts, data):
    if parts == ['api', 'answer']:                  # from the user's own Claude, to a prompt made here
        number = int(data['id'])
        if number not in asked:
            raise LookupError('That prompt is gone. Add the video again.')
        answer, was = str(data['answer']), asked[number]
        try:
            claude_pick.pasted(was['sents'], 1, answer)
        except SystemExit as e:
            raise ValueError(str(e))                # while the prompt is still there to try again
        find(was['project'], was['count'], answer=answer)
        jobs.remove(number)
        page.reply({})
    elif parts == ['api', 'make']:
        add(data)
        page.reply({})
    elif len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'go-on':      # with a stream that was stopped
        project = engine.load(folder_of(parts[2]))
        if any(i['project'] == parts[2] and i['kind'] == 'make' and i['running'] for i in jobs.items):
            raise ValueError('It is going on already')
        add({k: project[k] for k in ('video', 'stream', 'count', 'pack', 'faster')} | dict(redo=False), parts[2])
        page.reply({})
    elif len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'find':       # more shorts
        folder_of(parts[2])
        find(parts[2], min(max(int(data['count']), 1), 30), str(data['picker']))
        page.reply({})
    elif parts == ['api', 'queue', 'remove']:
        jobs.remove(int(data['id']))
        asked.pop(int(data['id']), None)
        page.reply({})
    elif len(parts) == 4 and parts[:2] == ['api', 'open']:          # in the computer's own player, or its folder
        folder, n = folder_of(parts[2]), parts[3]
        os.startfile(folder if n == 'folder' else engine.made(folder, int(n)))
        page.reply({})
    elif parts == ['api', 'nvidia']:
        jobs.start('shorts', '', lambda: downloads.nvidia(say), 'setup', "Nvidia's library")
        page.reply({})
    elif parts == ['api', 'claude-key']:
        claude_pick.keep_key(str(data['key']).strip())
        page.reply({})
    elif len(parts) == 3 and parts[:2] == ['api', 'export']:
        folder = folder_of(parts[2])
        numbers = [int(n) for n in data['clips']]
        project = engine.load(folder)
        if not numbers or not all(bool(project.get('stream')) <= n <= len(project['clips']) for n in numbers):
            raise ValueError('Tick the clips to export')
        if data.get('join'):                        # one long video of a stream's shorts
            if not project.get('stream'):
                raise ValueError('Only the shorts of a stream can be joined')
            clips = sorted((project['clips'][n - 1] for n in set(numbers)), key=lambda c: c['s'])
            for a, b in zip(clips, clips[1:]):
                if b['s'] < a['e']:
                    raise ValueError(f'"{a["title"]}" and "{b["title"]}" show some of the same. Untick one, or make it shorter.')
            with engine.edits:
                engine.save(folder, dict(engine.load(folder), joined=sorted(set(numbers))))
            numbers = [0]
        jobs.start('shorts', parts[2], lambda: export(folder, numbers), 'export', parts[2])
        page.reply({})
    elif parts == ['api', 'fixes', 'forget']:
        fixes.remember(str(data['wrong']))
        page.reply({})
    elif len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'fix':        # a word that is wrong all through the video
        wrong, right = fixes.checked(data['wrong'], data['right'])
        with engine.edits:
            folder, fix = folder_of(parts[2]), {wrong: right}
            project, heard = engine.load(folder), json.loads((folder / 'words.json').read_text(encoding='utf-8'))
            heard.setdefault('raw', heard['words'])
            heard['words'] = fixes.in_words(heard['words'], fix)
            for clip in [*project['clips'], *filter(None, [project.get('whole')])]:
                clip['captions'] = [[a, b, fixes.in_text(text, fix)] for a, b, text in clip['captions']]
            engine.write(folder / 'words.json', json.dumps(heard))
            engine.save(folder, project)
            if data['always']:
                fixes.remember(wrong, right)
        page.reply({})
    elif len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'short':      # from the part the user chose
        folder = folder_of(parts[2])
        clip = engine.own(folder, float(data['start']), float(data['end']))
        with engine.edits:
            project = engine.load(folder)
            project['clips'].append(clip)
            engine.save(folder, project)
        page.reply(dict(n=len(project['clips'])))          # a stream that is being listened to adds shorts too
    elif len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'drop':       # only hidden: a short's number is also its file's name
        with engine.edits:
            folder = clip_of(parts[2], data['n'])[0]
            project = engine.load(folder)
            project['clips'][int(data['n']) - 1]['dropped'] = bool(data['dropped'])
            engine.save(folder, project)
        page.reply({})
    elif parts == ['api', 'style']:
        styles.save(styles.checked(data))
        page.reply({})
    elif len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == '0':
        with engine.edits:
            folder, long = clip_of(parts[2], 0)
            project = engine.load(folder)
            if project.get('stream'):
                raise ValueError('Only the shorts of a stream can be edited')
            project['whole'] = dict(captions=cleaned_captions(data, long['e'] + 1), mask=bool(data['mask']))
            engine.save(folder, project)
        page.reply(engine.whole(folder, project))
    elif len(parts) == 4 and parts[:2] == ['api', 'project']:
        with engine.edits:
            folder, clip = clip_of(*parts[2:])
            project = engine.load(folder)
            clip = cleaned(data, clip)
            words = json.loads((folder / 'words.json').read_text(encoding='utf-8'))['words']
            clip = engine.trim(project['video'], clip, float(data['start']), float(data['end']), words, pack.load(project.get('pack', 'tarkov')))
            project['clips'][int(parts[3]) - 1] = clip
            engine.save(folder, project)
        page.reply(clip)
    else:
        raise LookupError('Not found')
