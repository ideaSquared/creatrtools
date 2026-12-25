"""One long job at a time, run in the background, for every tool."""
import threading

busy = threading.Lock()
job = dict(tool='', running=False, project='', text='', error='')


def start(tool, project, task):
    """Run task in the background. It reports progress with jobs.job.update(text=...)."""
    if not busy.acquire(blocking=False):
        raise ValueError('Still working on the last job')
    job.update(tool=tool, running=True, project=project, text='Starting', error='')

    def run():
        try:
            task()
            job.update(text='Done')
        except (Exception, SystemExit) as e:
            job.update(error=str(e))
        finally:
            job.update(running=False)
            busy.release()
    threading.Thread(target=run, daemon=True).start()


def seen_by(tool):
    """The job as one tool's page should see it: nothing, if it belongs to another tool."""
    return job if job['tool'] == tool else dict(tool=tool, running=False, project='', text='', error='')
