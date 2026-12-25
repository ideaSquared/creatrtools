import sys, threading, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import jobs


class Queue(unittest.TestCase):
    def test_in_order_past_a_failure_and_without_removed_ones(self):
        go, done = threading.Event(), []

        def fail(say):
            raise SystemExit('no')
        first = jobs.start('a', lambda say: (say('50%'), go.wait(5), 'a.srt')[2])
        bad = jobs.start('b', fail)
        gone = jobs.start('c', lambda say: done.append('gone'))
        last = jobs.start('d', lambda say: done.append('last'))
        jobs.remove(gone['id'])
        until = time.time() + 5
        while first['text'] != '50%' and time.time() < until:
            time.sleep(0.01)
        self.assertEqual((first['state'], last['state']), ('running', 'waiting'))
        with self.assertRaises(ValueError):
            jobs.remove(first['id'])
        go.set()
        while jobs.busy() and time.time() < until:
            time.sleep(0.01)
        self.assertEqual((first['state'], first['file'], bad['state'], bad['text'], last['state'], done), ('done', 'a.srt', 'failed', 'no', 'done', ['last']))


if __name__ == '__main__':
    unittest.main()
