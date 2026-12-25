"""Long jobs, one at a time, in the order they were asked for. Closing the app forgets them."""
import itertools, subprocess, threading

items = []                              # every job since the app opened, oldest first, until the user clears it
numbers = itertools.count(1)
lock = threading.Condition()
tasks = {}                              # job number: what to run


def start(name, task):
    """Put task in the queue. It gets a function to say how it is getting on, and returns the file it made, if any."""
    item = dict(id=next(numbers), name=name, state='waiting', text='Waiting', file='')
    with lock:
        if not worker.is_alive():
            worker.start()
        items.append(item)
        tasks[item['id']] = task
        lock.notify_all()
    return item


def work():
    while True:
        with lock:
            while not (item := next((i for i in items if i['state'] == 'waiting'), None)):
                lock.wait()
            task = tasks.pop(item['id'])
            item.update(state='running', text='Starting')
        try:
            made = task(lambda text: item.update(text=text))
            item.update(state='done', text='Done', file=str(made or ''))
        except subprocess.CalledProcessError:       # its own text is the whole command
            item.update(state='failed', text='ffmpeg could not read the video')
        except (Exception, SystemExit) as e:        # the next one still runs
            item.update(state='failed', text=str(e) or type(e).__name__)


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
    return any(i['state'] in ('waiting', 'running') for i in items)
