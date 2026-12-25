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

    def test_an_export_does_not_wait_for_a_long_job_and_moving_waits_for_both(self):
        go, order = threading.Event(), []
        jobs.start('t', '', lambda: (go.wait(5), order.append('long')), 'make')
        short = jobs.start('t', '', lambda: order.append('export'), 'export')
        jobs.start('t', '', lambda: order.append('move'), 'move')
        after = jobs.start('t', '', lambda: order.append('export after'), 'export')
        until = time.time() + 5
        while short['running'] and time.time() < until:
            time.sleep(0.01)
        self.assertEqual((order, after['state']), (['export'], 'waiting'))
        go.set()
        while jobs.busy() and time.time() < until:
            time.sleep(0.01)
        self.assertEqual(order, ['export', 'long', 'move', 'export after'])


if __name__ == '__main__':
    unittest.main()
