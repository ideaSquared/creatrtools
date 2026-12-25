"""What the Shorts page can ask for. Nothing is rendered until it is exported."""
import functools, json, re, subprocess, sys, threading
from pathlib import Path

import jobs
import paths
from shorts import claude_pick, downloads, engine, look, pack

QUEUE = paths.ROOT / 'render-queue.txt'             # optional, not in Git: the path of a script that shares this computer's renders
edits = threading.Lock()                # one change to clips.json at a time
drawing = threading.Lock()              # one thumbnail at a time
prompt = dict(text='')                  # the last one made for the user's own Claude


def projects():
    return sorted(p.parent.name for p in engine.OUT.glob('*/clips.json') if isinstance(engine.load(p.parent), dict))


def folder_of(name):
    if name not in projects():
        raise LookupError('No such video')
    return engine.OUT / name


def cleaned(edit, clip):
    """The clip with the user's changes, or ValueError saying what is wrong."""
    length = clip['e'] - clip['s'] + 0.25
    captions = []
    for a, b, text in edit['captions']:
        a, b, text = float(a), float(b), ' '.join(str(text).split())
        if not 0 <= a < b <= length + 0.01:
            raise ValueError(f'"{text}": the start must come before the end, inside the {length:.1f} second clip')
        if text:
            captions.append([round(a, 2), round(b, 2), text])
    if edit['layout'] not in ('auto', 'fill', 'whole'):
        raise ValueError('Unknown layout')
    start, end = float(edit['start']), float(edit['end'])
    if not 3 <= end - start <= 180:
        raise ValueError('A clip must be 3 to 180 seconds long')
    title = ' '.join(str(edit['title']).split())[:100] or clip['title']         # 100 is YouTube's limit
    return dict(clip, title=title, captions=sorted(captions), layout=edit['layout'], brighten=bool(edit['brighten']), mask=bool(edit['mask']), card=bool(edit['card']), cut=bool(edit['cut']))


@functools.lru_cache(200)
def thumbnail(name, n, key):
    """key is only there to make a new one when the clip's look changes."""
    project = engine.load(engine.OUT / name)
    return engine.thumbnail(project['video'], project['clips'][n - 1])


def export(folder, numbers):
    """Render clips one by one, at low priority so that the computer stays quick. With render-queue.txt, each waits for its turn."""
    queue = [sys.executable, QUEUE.read_text(encoding='utf-8').strip()] if QUEUE.exists() else []
    clips = engine.load(folder)['clips']
    for i, n in enumerate(numbers, 1):
        which = f'clip {n} ({i} of {len(numbers)})'
        jobs.job.update(text=f'Exporting {which}')
        minutes = max(1, round((clips[n - 1]['e'] - clips[n - 1]['s']) / 60))        # about as long as the clip itself
        turn = [*queue, '-n', f'Short {n}', '-m', str(minutes)] if queue else []
        program = [sys.executable] if paths.INSTALLED else [sys.executable, '-u', '-m', 'shorts.engine']         # main.py passes --export on
        p = subprocess.Popen([*turn, *program, str(folder), '--export', str(n)],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', cwd=paths.ROOT,
                             creationflags=getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        said = ''
        for line in p.stdout:
            said = line.strip() or said
            waiting = said.startswith('render.py: waiting')
            jobs.job.update(text=f'Waiting for another render before {which}' if waiting else f'Exporting {which}')
        if p.wait():
            raise RuntimeError(f'Could not export clip {n}: {said}')


def clip_of(name, n):
    """(folder, clip) or LookupError."""
    folder, n = folder_of(name), int(n)
    clips = engine.load(folder)['clips']
    if not 1 <= n <= len(clips):
        raise LookupError('No such clip')
    return folder, clips[n - 1]


def get(page, parts):
    if len(parts) == 2 and parts[0] == 'art' and re.fullmatch(r'[a-z-]+\.png', parts[1]):
        page.reply((engine.HERE / 'art' / parts[1]).read_bytes(), kind='image/png')
    elif parts == ['api', 'packs']:
        page.reply([dict(id=k, name=p['name'], about=p['about']) for k, p in pack.every().items()])
    elif parts == ['api', 'setup']:
        page.reply(dict(card=downloads.card(), nvidia=bool(downloads.nvidia_folders()), claude=bool(claude_pick.key())))
    elif parts == ['api', 'prompt']:
        page.reply(prompt)
    elif parts == ['api', 'projects']:
        page.reply(projects())
    elif parts == ['api', 'job']:
        page.reply(jobs.seen_by('shorts'))
    elif len(parts) == 3 and parts[:2] == ['api', 'project']:
        folder = folder_of(parts[2])
        project, done = engine.load(folder), engine.exports(folder)
        words = json.loads((folder / 'words.json').read_text(encoding='utf-8'))['words']
        page.reply(dict(clips=project['clips'], folder=str(folder), words=[[w['s'], w['e']] for w in words], exported={
            n: done.get(str(n)) == engine.key(c) for n, c in enumerate(project['clips'], 1) if str(n) in done}))
    elif parts == ['api', 'layout']:
        page.reply(dict(hud=look.HUD, hudBottom=look.HUD_BOTTOM, hudArea=look.HUD_AREA, gameTop=engine.GAME_TOP, game=engine.GAME, hudTop=engine.HUD_TOP,
                        hudGame=engine.HUD_GAME, squareTop=engine.SQUARE_TOP, cardTime=engine.CARD_TIME, cardMargin=engine.CARD_MARGIN,
                        swears=engine.SWEARS.pattern, look=engine.LOOK))
    elif len(parts) == 3 and parts[0] == 'thumb':
        folder, clip = clip_of(*parts[1:])
        with drawing:
            page.reply(thumbnail(parts[1], int(parts[2]), engine.key(clip)), kind='image/jpeg')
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


def post(page, parts, data):
    if parts in (['api', 'make'], ['api', 'prompt']):
        video = Path(str(data['video']).strip().strip('"'))
        if not video.is_file():
            raise ValueError('No video at that path')
        count, claude, redo = min(max(int(data['count']), 1), 30), bool(data['claude']), bool(data['redo'])
        faster, answer, say = bool(data['faster']), str(data.get('answer', '')), lambda t: jobs.job.update(text=t)
        kind = str(data['pack'])
        pack.load(kind)                 # refuse an unknown one now
        if parts[1] == 'prompt':        # what to ask the user's own Claude. The page then sends its answer to make
            jobs.start('shorts', '', lambda: prompt.update(text=claude_pick.to_paste(engine.listen(video, redo, say, kind, faster)[4], count)))
        else:
            jobs.start('shorts', '', lambda: jobs.job.update(project=engine.make(video, count, claude, redo, say, kind, faster, answer).name))
        page.reply(jobs.job)
    elif parts == ['api', 'nvidia']:
        jobs.start('shorts', '', lambda: downloads.nvidia(lambda t: jobs.job.update(text=t)))
        page.reply(jobs.job)
    elif parts == ['api', 'claude-key']:
        claude_pick.keep_key(str(data['key']).strip())
        page.reply({})
    elif len(parts) == 3 and parts[:2] == ['api', 'export']:
        folder = folder_of(parts[2])
        numbers = [int(n) for n in data['clips']]
        if not numbers or not all(1 <= n <= len(engine.load(folder)['clips']) for n in numbers):
            raise ValueError('Tick the clips to export')
        jobs.start('shorts', parts[2], lambda: export(folder, numbers))
        page.reply(jobs.job)
    elif len(parts) == 4 and parts[:2] == ['api', 'project']:
        with edits:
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
