"""Offline tests for research studies and standalone replay."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import field
import desk
import replicate as r
import studies
import research
import numpy as np


class ResearchDeskTests(unittest.TestCase):
    def test_independent_solvers(self):
        for name in research.CONTROLS:
            for case in field.m.experiments.run(name,2)[1]:
                with self.subTest(name=name):
                    self.assertTrue(r.check(name,case)['agrees'])
                    self.assertFalse(r.check(name,dict(case,score=case['score']+.001))['agrees'])
        for case in field.m.colors(0,9)[1]:
            self.assertTrue(r.check('color',case)['agrees'])

    def test_held_out_groups_never_choose_split(self):
        rows=[[[x,x%3,x] for x in range(8)] for _ in range(18)]
        study=dict(features=['x','y'],target='Test score',groups=rows)
        before=r.hypothesize(study)
        for batch in rows[12:]:
            for row in batch:row[-1]*=-1
        after=r.hypothesize(study)
        self.assertEqual(before['question'],after['question'])
        self.assertEqual(before['verdict'],'Direction repeated')
        self.assertEqual(after['verdict'],'Direction reversed')
        self.assertIsNone(r.hypothesize(dict(study,groups=rows[:4])))

    def test_paired_transfer(self):
        data=studies.transfer_inputs()
        for pairs in (data['source'],data['target']):
            self.assertEqual(len(pairs),128)
            for low,high in pairs:
                self.assertLess(low['coverage'],high['coverage'])
                self.assertEqual(len(low['view']),len(high['view']))
        for pair in data['source']:
            self.assertEqual([[min(abs(i-j),12-abs(i-j)) for i,j in v['view'][-4:]] for v in pair],[[2,3,4,5]]*2)
        self.assertEqual(r.transfer(data)['verdict'],'Direction reversed')

    def test_directory_and_report(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            with self.assertRaises(ValueError):desk.Desk(p/'sky')
            field.init(p)
            try:
                with field.db:
                    rows=field.m.experiments.run('thermal',0)[1]
                    field.db.execute("UPDATE leaders SET data=? WHERE name='thermal'",(json.dumps(rows),))
                with patch('threading.Thread.start'):
                    runner=desk.Desk(p)
                    self.assertIsNone(runner.state()['report'])
                    studies.report(p)
                    study=runner.state()['report']['studies']['thermal']
                    self.assertEqual(len(study['checks']),3)
                    self.assertIsNone(study['hypothesis'])
                    self.assertEqual(study['refs']['papers'],[])
            finally:field.db.close()


if __name__=='__main__':unittest.main()
