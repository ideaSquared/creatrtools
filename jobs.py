"""Long jobs, for every tool, in the order they were asked for. One export runs beside one of the others, so that a finished
short does not wait for a stream of hours. Moving the files runs alone. Closing the app forgets them."""
import itertools, subprocess, threading

items = []                              # every job since the app opened, oldest first, until the user clears it
here = threading.local()                # here.item: the job that this thread is running
numbers = itertools.count(1)
lock = threading.Condition()
tasks = {}                              # job number: what to run


def tell(**what):
    """How the job that calls this is getting on."""
    here.item.update(what)


def start(tool, project, task, kind='', name=''):
    """Put task in the queue. Returns what the page sees of it."""
    item = dict(id=next(numbers), tool=tool, project=project, kind=kind, name=name, state='waiting', running=True, text='Waiting', error='')
    with lock:
        for w in workers:
            if not w.is_alive():
                w.start()
        items.append(item)
        tasks[item['id']] = task
        lock.notify_all()
    return item


def next_for(exports):
    """The job to run now, for the worker that does the exports or the one that does the rest."""
    running = [i for i in items if i['state'] == 'running']
    if any(i['kind'] == 'move' for i in running):
        return None
    for i in items:
        if i['state'] == 'waiting' and i['kind'] == 'move':         # what was asked for after it waits too
            return None if running or exports else i
        if i['state'] == 'waiting' and (i['kind'] == 'export') == exports:
            return i


def work(exports):
    while True:
        with lock:
            while not (item := next_for(exports)):
                lock.wait()
            here.item, task = item, tasks.pop(item['id'])
            item.update(state='running', text='Starting')
        try:
            task()
            item.update(state='done', text='Done', running=False)
        except subprocess.CalledProcessError:       # its own text is the whole command
            item.update(state='failed', error='ffmpeg could not read the video', running=False)
        except (Exception, SystemExit) as e:        # the next one still runs
            item.update(state='failed', error=str(e) or type(e).__name__, running=False)
        with lock:
            lock.notify_all()


def remove(number):
    """Take a job out of the queue, or a finished one off the list. One that is running stays."""
    with lock:
        item = next((i for i in items if i['id'] == number), None)
        if item and item['state'] == 'running':
            raise ValueError('That one has started already')
        if item:
            items.remove(item)
            tasks.pop(number, None)


workers = [threading.Thread(target=work, args=(exports,), daemon=True) for exports in (False, True)]


def busy():
    return any(i['running'] for i in items)
