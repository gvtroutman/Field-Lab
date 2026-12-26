"""Cross-check sparse geometry by scanning padded binary volumes."""
import numpy as np
from scipy.ndimage import label


def scan(cells):
    points = np.asarray(cells)
    if points.min() < 0 or points.max() >= len(points):
        raise ValueError('Invalid coordinates')
    mask = np.zeros(tuple(points.max(axis=0)+3), dtype=np.int8)
    mask[tuple((points+1).T)] = 1
    if mask.sum() != len(points) or label(mask)[1] != 1:
        raise ValueError('Expected distinct face-connected cells')
    views, area, gaps = [], 0, 0
    for axis in range(3):
        rays = np.moveaxis(mask, axis, 0)
        projection = rays.any(axis=0)
        views.append(tuple(map(tuple, (np.argwhere(projection)-1).tolist())))
        area += int(np.count_nonzero(rays[1:] != rays[:-1]))
        starts = np.count_nonzero(rays[1:] > rays[:-1])
        gaps += int(starts - projection.sum())
    return dict(volume=int(mask.sum()), area=area, views=tuple(views),
                footprint=sum(map(len, views)), gaps=gaps)


def verify(report):
    from conjectures import shapes, measure
    # Counts of fixed polycubes (rotations and reflections retained).
    counts = [1, 3, 15, 86, 534, 3481, 23502]
    if any(report[key] != sum(counts[:report[size]]) for key, size in
           [('total', 'limit'), ('training_count', 'train')]):
        raise ValueError('Unexpected enumeration count')
    for cells in shapes(report['limit']):
        if scan(cells) != measure(cells):
            raise ValueError(f'Independent measurements disagree for {cells}')
    for result in report['results']:
        rule = result['rule']
        rows = [scan(e['cells']) for e in result['evidence']]
        if result['status'] != 'refuted':
            continue
        if 'inputs' in rule:
            x, y = rows
            if all(x[k] == y[k] for k in rule['inputs']) and x[rule['determines']] != y[rule['determines']]:
                continue
        else:
            a, b = rule['area_coefficients']
            if rows[0]['area'] != a*rows[0]['footprint'] + b*rows[0]['gaps']:
                continue
        raise ValueError(f'Invalid counterexample for {rule}')
