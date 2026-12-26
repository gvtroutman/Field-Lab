"""Isolation, durability and race tests with no access to the working registry."""
from concurrent.futures import ThreadPoolExecutor
import json
import tempfile
import unittest

from replication import Registry


class RoundTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name
        self.registry = Registry(self.path)
        self.call = self.registry.request
        self.plan = dict(question='How much?', direction='higher', goal=2, unit='L', method='Equal inputs.')
        self.round = self.call(dict(op='create', plan=self.plan, teams=['A','B','C']))
        self.rid = self.round['id']

    def payload(self, i):
        return dict(self.round['teams'][i], op='submit', id=self.rid, plan=self.plan,
                    rows=[['site','1',1,2]], independent=True, note='Independent test.')

    def test_blind_and_restart(self):
        self.call(self.payload(0), public=True)
        self.call(self.payload(1))
        restarted = Registry(self.path)
        joined = restarted.request(dict(op='join', token=self.payload(0)['token']), public=True)
        self.assertEqual(set(joined), {'id','team','plan','submitted','closed'})
        self.assertTrue(joined['submitted'])
        view = restarted.request(dict(op='view',id=self.rid))
        self.assertNotIn('rows',json.dumps(view))
        self.assertNotIn('note',json.dumps(view))
        with self.assertRaises(ValueError):
            self.call(dict(op='close',id=self.rid,received=['A']))
        final = self.call(dict(op='close',id=self.rid,received=['A','B']))
        self.assertNotIn('token',json.dumps(final))
        self.assertEqual(final['teams'][0]['rows'],self.payload(0)['rows'])
        self.assertEqual(restarted.request(dict(op='view',id=self.rid)),final)
        with self.assertRaises(ValueError):
            self.call(self.payload(2),public=True)

    def test_reject_edits(self):
        for change in [dict(plan=dict(self.plan,goal=3)),dict(team='C'),dict(id='wrong'),
                       dict(token='wrong'),dict(independent=False),dict(note=' '),
                       dict(rows=[['x','1',0,float('nan')]]),dict(rows=[['x','1',True,1]]),
                       dict(rows=[['x','1',0,1]]*2),dict(rows=[])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.call({**self.payload(0),**change}, public=True)
        self.call(self.payload(0))
        with self.assertRaises(ValueError):
            self.call(dict(op='close',id=self.rid,received=['A']))

    def test_relay_restrictions(self):
        for op in ('list','view','close','create'):
            with self.assertRaises(ValueError):
                self.call(dict(op=op,id=self.rid,teams=['A','B'],plan=self.plan),public=True)
        with self.assertRaises(ValueError):
            self.call(dict(op='create',teams=['Field','field'],plan=self.plan))

    def test_concurrent_submission(self):
        def submit(n):
            try:
                self.call(dict(self.payload(0),note=str(n)),public=True)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(submit,range(8))),1)


if __name__ == '__main__':
    unittest.main()
