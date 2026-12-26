"""Conjectures about finite face-connected voxel sets, up to translation."""
import argparse
import json
from itertools import combinations, product
from pathlib import Path


def neighbors(point):
    for i in range(3):
        for step in (-1, 1):
            yield point[:i] + (point[i] + step,) + point[i+1:]


def normalize(points):
    x, y, z = map(min, zip(*points))
    return tuple(sorted((a-x, b-y, c-z) for a, b, c in points))


def shapes(limit):
    layer = {((0, 0, 0),)}
    for size in range(1, limit+1):
        yield from sorted(layer)
        if size < limit:
            layer = {normalize(shape + (p,)) for shape in layer
                     for p in {q for cell in shape for q in neighbors(cell)} - set(shape)}


def measure(shape):
    cells = set(shape)
    area = sum(q not in cells for p in cells for q in neighbors(p))
    views, gaps = [], 0
    for i in range(3):
        lines = {}
        for p in shape:
            lines.setdefault(p[:i] + p[i+1:], []).append(p[i])
        views.append(tuple(sorted(lines)))
        # Lexicographic cell order visits each line in increasing depth.
        gaps += sum(b > a+1 for line in lines.values() for a, b in zip(line, line[1:]))
    return dict(volume=len(shape), area=area, views=tuple(views),
                footprint=sum(map(len, views)), gaps=gaps)


def learn(rows):
    rules = []
    for n in (1, 2):
        for inputs in combinations(('volume', 'views', 'area', 'gaps'), n):
            for target in ('volume', 'area', 'gaps'):
                if target in inputs:
                    continue
                groups = {}
                for _, row in rows:
                    key = tuple(row[k] for k in inputs)
                    if groups.setdefault(key, row[target]) != row[target]:
                        break
                else:
                    if len(groups) < len(rows):
                        rules.append(dict(inputs=inputs, determines=target))
    for a, b in product(range(-3, 4), repeat=2):
        if all(r['area'] == a*r['footprint'] + b*r['gaps'] for _, r in rows):
            rules.append(dict(area_coefficients=(a, b)))
    return rules


def challenge(rule, rows):
    seen = {}
    for shape, r in rows:
        if 'area_coefficients' in rule:
            a, b = rule['area_coefficients']
            if r['area'] != a*r['footprint'] + b*r['gaps']:
                return [shape]
        else:
            key = tuple(r[k] for k in rule['inputs'])
            other, previous = seen.setdefault(key, (shape, r))
            if previous[rule['determines']] != r[rule['determines']]:
                return [other, shape]
    return []


def experiment(train=5, limit=7):
    if not 2 <= train < limit <= 7:
        raise ValueError('Use 2 <= train < limit <= 7')
    rows = [(s, measure(s)) for s in shapes(limit)]
    training = [(s, r) for s, r in rows if len(s) <= train]
    results = []
    for rule in learn(training):
        witness = challenge(rule, rows)
        results.append(dict(rule=rule, status='refuted' if witness else 'unrefuted within bounds',
                            evidence=[dict(cells=s, **measure(s)) for s in witness]))
    return dict(version=1, train=train, limit=limit, training_count=len(training),
                total=len(rows), results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--train', type=int, default=5)
    parser.add_argument('--limit', type=int, default=7)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.verify:
        saved = json.loads(args.path.read_text())
        report = experiment(saved['train'], saved['limit'])
        if json.loads(json.dumps(report)) != saved:
            raise ValueError('Evidence differs from deterministic replay')
    else:
        report = experiment(args.train, args.limit)
    from check_geometry import verify
    verify(report)
    if not args.verify:
        with args.path.open('x') as out:
            json.dump(report, out, indent=2)
    print('Verified', report['total'], 'shapes')
    for result in report['results']:
        print(result['rule'], result['status'])


if __name__ == '__main__':
    main()
