"""Packs: what the tool knows about one kind of video. Each is a folder in packs/.

pack.json   name, about: shown when choosing. listen: names to listen for. exciting: words that make a moment worth clipping.
            telling: {points: words} that make a good title.
code.py     optional. find(video, start, end) -> [{at, kind}], the events a clip should build up to, with kind death or extraction.
            examine(video, start, end, found) -> {hud, raid, lift}, what a clip looks like. See look.py.
            card(video, at, kind) -> a 1080x1920 picture to show when that event happens.
"""
import importlib, json
from pathlib import Path
from types import SimpleNamespace

from shorts import look

FOLDER = Path(__file__).parent / 'packs'


def every():
    """{id: pack.json}, with the one that works on anything last."""
    found = {f.parent.name: json.loads(f.read_text(encoding='utf-8')) for f in sorted(FOLDER.glob('*/pack.json'))}
    return dict(sorted(found.items(), key=lambda x: x[0] == 'any'))


def load(name):
    if name not in every():
        raise LookupError('No such pack')
    about = every()[name]
    code = importlib.import_module(f'shorts.packs.{name}.code') if (FOLDER / name / 'code.py').exists() else None
    return SimpleNamespace(id=name, listen=about['listen'], exciting=set(about['exciting'].split()),
                           telling={w: int(points) for points, words in about['telling'].items() for w in words.split()},
                           find=code.find if code else lambda video, start, end: [], examine=code.examine if code else look.plain, card=code.card if code else None)
