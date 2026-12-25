"""Long jobs, for every tool: one at a time, in the order they were asked for. Closing the app forgets them."""
import itertools, subprocess, threading

items = []                              # every job since the app opened, oldest first, until the user clears it
job = dict(tool='', text='')            # the one that is running. It reports progress with jobs.job.update(text=...)
numbers = itertools.count(1)
lock = threading.Condition()
tasks = {}                              # job number: what to run


def start(tool, project, task, kind='', name=''):
    """Put task in the queue. Returns what the page sees of it."""
    item = dict(id=next(numbers), tool=tool, project=project, kind=kind, name=name, state='waiting', running=True, text='Waiting', error='')
    with lock:
        if not worker.is_alive():
            worker.start()
        items.append(item)
        tasks[item['id']] = task
        lock.notify()
    return item


def work():
    global job
    while True:
        with lock:
            while not (item := next((i for i in items if i['state'] == 'waiting'), None)):
                lock.wait()
            job, task = item, tasks.pop(item['id'])
            item.update(state='running', text='Starting')
        try:
            task()
            item.update(state='done', text='Done', running=False)
        except subprocess.CalledProcessError:       # its own text is the whole command
            item.update(state='failed', error='ffmpeg could not read the video', running=False)
        except (Exception, SystemExit) as e:        # the next one still runs
            item.update(state='failed', error=str(e) or type(e).__name__, running=False)


def remove(number):
    """Take a job out of the queue, or a finished one off the list. One that is running stays."""
    with lock:
        item = next((i for i in items if i['id'] == number), None)
        if item and item['state'] == 'running':
            raise ValueError('That one has started already')
        if item:
            items.remove(item)
            tasks.pop(number, None)


worker = threading.Thread(target=work, daemon=True)


def busy():
    return any(i['running'] for i in items)


def seen_by(tool):
    """The last job of one tool, for a page that only has one at a time."""
    return next((i for i in reversed(items) if i['tool'] == tool), dict(tool=tool, running=False, project='', text='', error=''))
