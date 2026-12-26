"""Offline tests for research studies and standalone replay."""
import json
import tempfile
import unittest
import subprocess
import sys
from zipfile import ZipFile
from pathlib import Path
from unittest.mock import patch

import field
import desk
import replicate as r
import studies
import integrity_audit
import research
import numpy as np


class ResearchDeskTests(unittest.TestCase):
    def test_sign_challenge(self):
        batch=[[0,0],[0,0],[1,2],[1,2]]
        reverse=[[x,-y] for x,y in batch]
        tie=[[x,0] for x,y in batch]
        h=dict(column=0,threshold=.5,direction=1)
        t=r.challenge(dict(followup=[batch,reverse,tie,batch[:2]]),h)
        self.assertEqual(t['reversals'],[1])
        self.assertEqual(t['excluded'],[3])
        self.assertEqual(t['positive'],1)
        self.assertEqual(t['p'],.875)
        self.assertEqual(t['predictionRange'],[-2,2])
        self.assertEqual(t['coverage'],.5)
        missing=r.challenge(dict(followup=[batch[:2]]),h)
        tests=[dict(p=.04),dict(p=.01),dict(p=.011),missing]
        r.holm(tests)
        self.assertEqual([x['adjustedP'] for x in tests],[.08,.04,.04,None])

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
                with patch('desk.threading.Thread'):
                    runner=desk.Desk(p)
                self.assertIsNone(runner.state()['report'])
                studies.report(p)
                study=runner.state()['report']['studies']['thermal']
                self.assertEqual(len(study['checks']),3)
                self.assertIsNone(study['hypothesis'])
                self.assertEqual(study['refs']['papers'],[])
                self.assertEqual(study['review']['maturity'],4)
                self.assertIsNone(study['review']['evidence']['Validated model'])
                reports=p/'reports'
                audited=integrity_audit.inspect_zip(reports/'package.zip')
                self.assertFalse(integrity_audit.failed(audited),audited)
                self.assertIn('Scientific integrity audit',(reports/'evidence.html').read_text(encoding='utf8'))
                with ZipFile(reports/'package.zip') as z:
                    self.assertIn('director.html',z.namelist())
                    self.assertIn('Autonomous research director',z.read('evidence.html').decode())
                    self.assertEqual(studies.director.replay(*[json.loads(z.read(k+'.json')) for k in
                                     ('director','inputs','audit','cross_lab','falsification')]),1)
                    self.assertIn('cross_lab.html',z.namelist())
                    self.assertIn('Cross-disciplinary discovery',z.read('evidence.html').decode())
                    self.assertEqual(studies.cross_lab.replay(json.loads(z.read('cross_lab.json'))),12)
                    self.assertIn('falsification.html',z.namelist())
                    self.assertIn('Falsification search',z.read('evidence.html').decode())
                    self.assertEqual(studies.falsification.replay(json.loads(z.read('inputs.json')),
                                     json.loads(z.read('falsification.json'))),3)
                    records=[json.loads(z.read(k+'.json')) for k in
                             ('inputs','summary','results','challenges','benchmarks')]
                self.check_audit_faults(records)
                studies.report(p)
                self.assertEqual(len(list((reports/'history').glob('*.zip'))),1)
                rows[0]['score']+=1
                with field.db:
                    field.db.execute("UPDATE leaders SET data=? WHERE name='thermal'",(json.dumps(rows),))
                updated=studies.report(p)['studies']['thermal']['review']
                self.assertEqual(updated['maturity'],3)
                self.assertNotEqual(updated['id'],study['review']['id'])
                self.assertEqual(len(list((reports/'history').glob('*.zip'))),2)
                with ZipFile(reports/'package.zip') as z:
                    z.extractall(p/'export')
                subprocess.run([sys.executable,'replicate.py'],cwd=p/'export',check=True)
                self.assertEqual(json.loads((p/'export/replayed.json').read_text()),
                                 json.loads((p/'export/results.json').read_text()))
            finally:field.db.close()

    def check_audit_faults(self,records):
        # Reseal changed records to test scientific checks independently of file hashes.
        for fault,match in [('maturity','Maturity'),('leak','leakage'),('budget','budget'),
                            ('bias','metrics'),('tolerance','tolerance'),('benchmark','Benchmark'),
                            ('chronology','chronology'),('status','Unsupported'),('faults','Injected')]:
            with self.subTest(fault=fault):
                inputs,s,r,c,b=json.loads(json.dumps(records))
                module=s['studies']['thermal']
                run=c['runs']['thermal']
                plan=run['plan']
                if fault=='maturity':module['review']['maturity']=10
                if fault=='leak':plan['trainDesigns'][0]=plan['designs'][0]
                if fault=='budget':plan['picks']['random'][0].pop()
                if fault=='bias':run['result']['metrics']['model']['bias']+=1
                if fault=='tolerance':
                    module['checks'][0]['tolerance']=r['results']['thermal']['checks'][0]['tolerance']=1
                if fault=='benchmark':b['thermal']['rows'][0]['values'].pop('independent')
                if fault=='chronology':run['scored']='2000-01-01T00:00:00+00:00'
                if fault=='status':module['review']['status']='Validated'
                if fault=='faults':run['result']['faults']['missed']=1
                run['commitment']=integrity_audit.digest(plan,True)
                module['review']['id']='QWX-THERMAL-'+integrity_audit.digest(
                    ['thermal',inputs['studies']['thermal'],r['results']['thermal'],s['sources'],b['thermal']])[:16]
                s['snapshot']=integrity_audit.digest([inputs,r,s['studies'],s['sources'],c,s['advanced']])
                report=integrity_audit.audit(inputs,s,r,c,b)
                self.assertFalse(report['errors'])
                self.assertIn(match,' '.join(report['modules']['thermal']['errors']))


if __name__=='__main__':unittest.main()
