"""Download a file the first time it is needed, and keep it."""
import hashlib, os, urllib.request


def fetch(address, to, say, what, check=''):
    """check is the file's SHA-256. The file only appears under its own name once it is complete."""
    if to.exists():
        return
    to.parent.mkdir(parents=True, exist_ok=True)
    part, seen = to.with_name(to.name + '.part'), hashlib.sha256()
    with urllib.request.urlopen(address, timeout=60) as r, part.open('wb') as f:
        size, got = int(r.headers['Content-Length'] or 0), 0
        while block := r.read(1 << 20):
            f.write(block); seen.update(block); got += len(block)
            if size:
                say(f'Getting {what}, only this once: {got * 100 // size}%')
    if got < size or check and seen.hexdigest() != check:
        part.unlink()
        raise RuntimeError(f'Could not finish getting {what}. Try again.')
    os.replace(part, to)
