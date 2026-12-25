"""Checks for hill climbing, the learning comparison, print checks, design goals and saved reviews."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import numpy as np
import trimesh
import field as f
import goals
import printing
import research
import workshop


class Climbing(unittest.TestCase):
    def test_climb_beats_its_start_and_replays(self):
        start = [3] * 12
        used, rows = research.climb('thermal', 1, start, tries=600)
        self.assertEqual(used, 600)
        self.assertGreater(rows[0]['score'], research.evaluate('thermal', start)[0])
        self.assertEqual((used, rows), research.climb('thermal', 1, start, tries=600))
        for r in rows:
            self.assertAlmostEqual(r['score'], research.evaluate('thermal', research.genome('thermal', r))[0])
        for r in research.climb('network', 2, None, tries=300)[1]:
            self.assertTrue(2 <= research.genome('network', r).sum() <= 8)

    def test_queue_moves_from_broad_search_to_climbing(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(research.exp, 'TRIES', 64):
            f.init(Path(folder))
            try:
                with f.db:
                    f.db.execute("UPDATE settings SET enabled=(name='lattice')")
                    f.db.execute("INSERT INTO jobs VALUES('lattice',?,'x',0,32,'[]')", (research.exp.LIMIT - 1,))
                    for expected in ('climb', 'polish'):
                        job = f.claim('test')
                        f.db.execute('UPDATE jobs SET until=0 WHERE n IS NULL')
                        retry = f.claim('test')
                        self.assertEqual((job['id'], job['climb']), (retry['id'], retry['climb']))
                        used, rows = research.climb('lattice', retry['id'], retry['climb'], tries=64)
                        retry['result'] = used, rows
                        self.assertTrue(f.finish(json.loads(json.dumps(retry))))
                        self.assertIn(expected, research.methods(f.db, 'lattice'))
                    for _ in range(research.exp.CLIMBS - 2):
                        self.assertTrue(f.claim('test'))
                    self.assertFalse(f.claim('test'))
            finally:
                f.db.close()

    def test_learning_must_earn_its_place(self):
        with tempfile.TemporaryDirectory() as folder:
            f.init(Path(folder))
            try:
                def use(rows):
                    f.db.execute('DELETE FROM duels')
                    f.db.executemany("INSERT INTO duels VALUES('shape',?,?,?)", [(i, *r) for i, r in enumerate(rows)])
                    return research.duel(f.db, 'shape')['use']
                self.assertEqual(use([]), 'plain')
                self.assertEqual(use([(1, 0)] * 99), 'plain')
                self.assertEqual(use([(1, 0), (0, 0)] * 60), 'learned')
                self.assertEqual(use([(0, 1), (1, 0)] * 60), 'plain')
            finally:
                f.db.close()

    def test_comparison_uses_one_pool(self):
        weights = np.zeros((2, 26))
        weights[:, 2] = 1
        tally = {}
        both = f.m.shapes(3, policy=dict(weights=weights, mode='both'), tally=tally)[1]
        plain = f.m.shapes(3)[1]
        self.assertEqual(tally['plain'], sum(r['passed'] for r in plain))
        self.assertTrue({r['index'] for r in plain} <= {r['index'] for r in both})


class Printing(unittest.TestCase):
    def test_wall_thickness_of_a_known_ball(self):
        ball = trimesh.creation.icosphere(4, .5)
        with patch.object(printing.geo, 'parameters', return_value=None), \
             patch.object(printing.geo, 'field', side_effect=lambda x, y, z, s: x*x + y*y + z*z - .25):
            self.assertAlmostEqual(printing.wall(0, 0, ball), 1, delta=.02)

    def test_flat_side_goes_down(self):
        cone = trimesh.creation.cone(1, 2)
        steep, up = printing.orient(cone)
        self.assertAlmostEqual(steep, 0)
        self.assertGreater(up[2], .99)

    def test_new_revision_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'bench' / 'builds').mkdir(parents=True)
            box = trimesh.creation.box((1, 1, 1))
            parts = [('a', 'A', box, box, [])]
            with patch.object(printing, 'BENCH', root / 'bench'), patch.object(printing.Bench, 'command'):
                bench = printing.Bench(root / 'prints')
                for _ in range(2):
                    bench._add('Test part', 'Test', '', parts, '', '')
            builds = [json.loads((root / 'bench' / 'builds' / f'test-part-r{i}.json').read_text()) for i in (1, 2)]
            self.assertNotIn('after', builds[0])
            self.assertEqual(builds[1]['after'], 'test-part-r1')


class Goals(unittest.TestCase):
    def test_sound_tile(self):
        r = goals.solve(dict(kind='panel', low=100, high=200, depth=80))
        self.assertGreater(r['score'], r['baseline'])
        band = np.linspace(100, 200, 61)
        curve = goals.absorption(band, [h / 2 for h in r['holes']], r['necks'], 80)
        self.assertAlmostEqual(curve.mean(), r['score'])
        self.assertTrue(((curve >= 0) & (curve <= 1)).all())
        body = goals.parts(r)[1][2]
        empty = sum(np.pi * (h / 2)**2 * n + 47**2 * (78 - n) for h, n in zip(r['holes'], r['necks']))
        self.assertAlmostEqual(body.volume, 100 * 100 * 78 - empty, delta=60)

    def test_low_frequency_limit_matches_textbook_resonance(self):
        # Classic lossless formula: f = c/2pi sqrt(A / (V L)), with end corrections.
        r, n, cavity = 3., 10., 50.
        scan = np.linspace(40, 1000, 9601)
        x = goals.cell_impedance(scan, r, n, cavity).imag
        found = scan[np.flatnonzero(x > 0)[0]]
        classic = goals.C / (2 * np.pi) * np.sqrt(np.pi * r**2 / (47**2 * cavity * (n + 1.7 * r))) * 1000
        self.assertLess(abs(found / classic - 1), .06)

    def test_heat_sink_respects_limits(self):
        r = goals.solve(dict(kind='sink', width=60, length=60, height=30, grams=60, rise=40, material='aluminum'))
        self.assertLessEqual(r['grams'], 60)
        self.assertLessEqual(r['height'], 30)
        self.assertGreater(r['score'], r['baseline'])
        self.assertAlmostEqual(goals.parts(r)[0][2].volume / 1000 * 2.7, r['grams'], delta=.5)
        for bad in (dict(kind='sink', width=60, length=60, height=30, grams=5, rise=40, material='aluminum'),
                    dict(kind='panel', low=300, high=200, depth=80), dict(kind='other')):
            with self.assertRaises(ValueError):goals.solve(bad)


class Saved(unittest.TestCase):
    def test_reviews_favorites_and_gallery_survive_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            f.init(p)
            try:
                rows = f.m.shapes(0)[1]
                for r in rows:r['passed'] = True
                f.db.execute("INSERT INTO jobs VALUES('shape',0,'x',0,48,?)", (json.dumps(rows),))
                f.db.commit()
                w = workshop.Workshop(f.db, threading.RLock(), p)
                w.post('/review', dict(id='wise-1-0', status='Follow up', notes='mine'))
                w.post('/reviews-import', dict(reviews={'wise-1-0': dict(status='Reviewed'), 'tess-1-0': dict(status='Reviewed')}))
                w.post('/favorite', dict(seed=rows[0]['seed'], index=rows[0]['index'], on=True))
                f.db.close()
                f.init(p)
                w = workshop.Workshop(f.db, threading.RLock(), p)
                self.assertEqual(w.reviews()['wise-1-0'], dict(status='Follow up', notes='mine'))
                self.assertIn('tess-1-0', w.reviews())
                state = w.shapes()
                self.assertEqual(state['total'], len(rows))
                self.assertEqual(state['favorites'], [[rows[0]['seed'], rows[0]['index']]])
                with self.assertRaises(ValueError):w.shape_file(1, 1, 'png')
                with self.assertRaises(ValueError):w.post('/review', dict(id='x', status='Nope'))
            finally:
                f.db.close()


if __name__ == '__main__':
    unittest.main()
