"""Keep everything the app makes and downloads in another folder, such as on a bigger drive."""
import json, os, shutil
from pathlib import Path

import jobs
import paths
import shorts.api
import thumbnails.api
from shorts import downloads, engine, fixes
from thumbnails import cutout, draw

USERS = (paths, engine, fixes, downloads, shorts.api, thumbnails.api, cutout, draw)         # each works out its own places from paths.DATA as it is loaded


def where():
    """missing: the folder is on a drive that is not connected."""
    return dict(folder=str(paths.DATA), missing=not Path(paths.DATA.anchor).exists())


def checked(chosen):
    """The CreatrTools folder inside the one the user chose, or ValueError."""
    if os.environ.get('CREATRTOOLS_DATA'):
        raise ValueError('The folder is set by CREATRTOOLS_DATA')
    chosen, old = Path(str(chosen)), paths.DATA
    new = chosen if chosen.name == 'CreatrTools' else chosen / 'CreatrTools'
    if not chosen.is_absolute() or not chosen.is_dir():
        raise ValueError('There is no such folder')
    if not Path(old.anchor).exists():
        raise ValueError(f'Connect the drive with {old} first')
    if new.resolve().is_relative_to(old.resolve()) or old.resolve().is_relative_to(new.resolve()):
        raise ValueError('Everything is kept there already')
    if new.exists() and any(new.iterdir()):
        raise ValueError(f'{new} has files in it already. Choose another folder')
    if size(old) + (1 << 30) > shutil.disk_usage(chosen).free:
        raise ValueError(f'There is not enough space there: it needs {size(old) / 1e9 + 1:.1f} GB')
    return new


def files(folder):
    return [f for f in folder.rglob('*') if f.is_file()]


def size(folder):
    return sum(f.stat().st_size for f in files(folder))


def changed(f, copy):
    """Some drives keep a time only to 2 seconds."""
    return not copy.exists() or f.stat().st_size != copy.stat().st_size or f.stat().st_mtime > copy.stat().st_mtime + 2


def move(new, say):
    """Copy everything, change over, and only then delete the old files. If the copying fails, nothing has changed."""
    old = paths.DATA

    def copy(f):
        to = new / f.relative_to(old)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, to)
    try:
        new.mkdir(parents=True, exist_ok=True)
        total, done = max(1, size(old)), 0
        for f in files(old):
            say(f'Copying, {done * 100 // total}%')
            copy(f)
            done += f.stat().st_size
        with shorts.api.edits:              # the user can go on working until here
            for f in files(old):
                if f.suffix == '.json' or changed(f, new / f.relative_to(old)):
                    copy(f)
            for f in new.glob('shorts/*/clips.json'):
                project = json.loads(f.read_text(encoding='utf-8'))
                if isinstance(project, dict) and Path(project['video']).is_relative_to(old):       # the video itself moves too
                    engine.save(f.parent, dict(project, video=str(new / Path(project['video']).relative_to(old))))
            paths.keep(new)
            for module in USERS:
                for name, value in list(vars(module).items()):
                    if isinstance(value, Path) and value.is_relative_to(old):
                        setattr(module, name, new / value.relative_to(old))
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)          # it was empty before
        raise
    say('Clearing the old folder')
    left = 0
    for f in files(old):
        try:
            if changed(f, new / f.relative_to(old)) and f.suffix != '.json':
                copy(f)
            f.unlink()
        except OSError:                     # in use, such as a video that is open
            left += 1
    for d in sorted((d for d in old.rglob('*') if d.is_dir()), reverse=True) + [old]:
        try:
            d.rmdir()
        except OSError:
            pass
    return left


def start(chosen):
    new, old = checked(chosen), paths.DATA

    def run():
        left = move(new, lambda text: jobs.job.update(text=text))
        if left:
            jobs.job.update(note=f'Done, but some files in {old} were in use ({left}). Close the app, then you can delete that folder.')
    jobs.start('shorts', '', run, 'move', f'Move everything to {new}')
