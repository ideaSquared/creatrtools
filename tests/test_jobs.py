import threading, time, unittest

import jobs


class Queue(unittest.TestCase):
    def test_in_order_past_a_failure_and_without_removed_ones(self):
        go, done = threading.Event(), []

        def fail():
            raise SystemExit('no')
        first = jobs.start('t', '', lambda: go.wait(5))
        bad = jobs.start('t', '', fail)
        gone = jobs.start('t', '', lambda: done.append('gone'))
        last = jobs.start('t', '', lambda: done.append('last'))
        jobs.remove(gone['id'])
        while first['state'] == 'waiting':
            time.sleep(0.01)
        with self.assertRaises(ValueError):
            jobs.remove(first['id'])
        go.set()
        until = time.time() + 5
        while jobs.busy() and time.time() < until:
            time.sleep(0.01)
        self.assertEqual((first['state'], bad['state'], bad['error'], last['state'], done), ('done', 'failed', 'no', 'done', ['last']))
        self.assertIs(jobs.seen_by('t'), last)


if __name__ == '__main__':
    unittest.main()
