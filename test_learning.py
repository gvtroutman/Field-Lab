"""Regression tests for learning, queue ownership and independent simulation."""
import tempfile
import unittest
from pathlib import Path

import field
import learning as L
import modules as m
import numpy as np


def example():
    rng = np.random.default_rng(44)
    batches = []
    for _ in range(16):
        x = rng.uniform(-1, 1, (20, 3))
        y = 2 + 3*x[:, 0]*x[:, 1] - 0.5*x[:, 2]**2
        batches.append(np.column_stack((x, y)).tolist())
    return batches


class Models(unittest.TestCase):
    def test_formula_and_generalization(self):
        batches = example()
        model = L.train('color', batches)
        self.assertIn('red*green', model['formula'])
        self.assertIn('blue²', model['formula'])
        self.assertLess(model['symbolic'], 1e-10)
        self.assertLess(model['surrogate'], model['baseline'])
        self.assertEqual(model['holdout'], 80)
        for row in batches[-1]:
            row[-1] += 10
        changed = L.train('color', batches)
        self.assertEqual(model['formula'], changed['formula'])
        self.assertGreater(changed['surrogate'], 2)

    def test_constant_data(self):
        model = L.train('color', [[[0, 0, 0, 3]]] * 12)
        self.assertEqual(model['terms'], [0])
        self.assertAlmostEqual(model['surrogate'], 0)

    def test_acquisition(self):
        # Two regressors disagree on the third feature.
        w = np.zeros((2, 26))
        w[:, 2] = 1
        w[:, 3] = [1, -1]
        features = np.zeros((7, 5))
        features[:, 0] = np.arange(7)
        features[0, 1] = 10
        features[1, 1] = 9
        features[2, 2] = 5
        picked = L.select_shapes({'weights': w}, features, 1)
        self.assertEqual(picked, [6, 0, 1, 2])
        rgb = np.zeros((192, 3))
        rgb[64, 0] = 255
        rgb[128, 1] = 255
        w = np.zeros((2, 13))
        w[:, 1] = 3
        w[:, 2] = [1, -1]
        for step, expected in [(1, 2), (2, 1)]:
            self.assertEqual(L.select_color({0,1,2}, {'weights':w}, rgb, step), expected)

    def test_exact_evaluator_and_tail(self):
        samples = []
        last = m.MODULES['color'][1] - 1
        result = m.colors(last, samples=samples)
        self.assertEqual(result, m.colors(last))
        self.assertEqual(len(samples), 33**3 % 64)
        self.assertAlmostEqual(max(r[-1] for r in samples),
                               max(t['score'] for t in result[1]))
        shape_samples = []
        result = m.shapes(0, samples=shape_samples)
        self.assertEqual(len(shape_samples), 4)
        self.assertEqual(sorted(r[-1] for r in shape_samples if r[-1]),
                         sorted(t['score'] for t in result[1]))


class Queue(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        field.init(self.folder)
        field.db.execute("UPDATE settings SET enabled=0 WHERE name!='color'")

    def tearDown(self):
        field.db.close()
        self.temp.cleanup()

    def test_persistence_and_no_double_training(self):
        for rows in example():
            job = field.claim('test')
            job.update(samples=rows, result=(min(64, 33**3-job['id']*64)*33**3, []))
            with field.db:
                self.assertTrue(field.finish(job))
                self.assertFalse(field.finish(job))
        before = field.status()['color']
        self.assertEqual(before['observed'], 16)
        self.assertEqual(before['learning']['batches'], 16)
        self.assertFalse(before['top'])
        field.db.close()
        field.init(self.folder)
        self.assertEqual(before, field.status()['color'])
        used = {r[0] for r in field.db.execute('SELECT id FROM jobs')}
        self.assertNotIn(field.claim('next')['id'], used)

    def test_coverage_and_reclaim(self):
        ids = [field.claim('test')['id'] for _ in range(m.MODULES['color'][1])]
        self.assertEqual(sorted(ids), list(range(562)))
        self.assertFalse(field.claim('busy'))
        field.db.execute('UPDATE jobs SET until=0 WHERE id=22')
        self.assertEqual(field.claim('retry')['id'], 22)


if __name__ == '__main__':
    unittest.main()
