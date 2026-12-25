"""Integration checks for the extended acquisition policies."""
import json
from pathlib import Path
import tempfile
import unittest
import field as f
import learning
import research
import numpy as np


class ExtendedLearning(unittest.TestCase):
    def test_all_designs_train_and_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            f.init(Path(folder))
            try:
                for name in research.BOUNDS:
                    with self.subTest(name=name):
                        with f.db:
                            f.db.execute('UPDATE settings SET enabled=(name=?)',(name,))
                            for _ in range(12):
                                job=f.claim('test')
                                job['result']=f.compute(job)
                                self.assertEqual(len(job['samples']),32)
                                self.assertTrue(f.finish(json.loads(json.dumps(job))))
                            model=learning.current(f.db,name)
                            self.assertEqual(model['samples'],384)
                            self.assertEqual(model['holdout'],96)
                            job=f.claim('test')
                            f.db.execute('UPDATE jobs SET until=0 WHERE name=?',(name,))
                            retry=f.claim('retry')
                            self.assertEqual(job['plan'],retry['plan'])
                            self.assertFalse(f.finish(job))
                            self.assertEqual(f.status()[name]['observed'],12)
            finally:f.db.close()

    def test_exhaustive_rules(self):
        available=set(range(75))
        model=learning.train('emergence',[[[*learning.rule_features(i),float(i%3)]] for i in range(16)])
        seen=set()
        for step in range(75):
            j=learning.select_rules(available,model,step)
            if step%5==0:self.assertEqual(j,min(available))
            available.remove(j)
            seen.add(j)
        self.assertEqual(seen,set(range(75)))
        rows=[]
        run=f.m.MODULES['emergence'][0]
        self.assertEqual(run(3,samples=rows),run(3))
        self.assertEqual(len(rows),32)
        self.assertEqual(rows[0][:-1],learning.rule_features(96).tolist())

    def test_guided_draw(self):
        options=[([i]*12,'explore') for i in range(4)]
        w=np.zeros((2,19))
        w[:,1]=[1.,-1.]
        self.assertEqual(research.choose('thermal',options,{'weights':w},1),options[-1])
