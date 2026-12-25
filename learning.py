"""Numerical search policies. Predictions never count as simulator results."""
import json
from itertools import combinations_with_replacement
import numpy as np

FEATURES = {'shape': ['gap', 'axis', 'radius', 'fold', 'area'],
            'color': ['red', 'green', 'blue']}
TARGET = {'shape': 'Verified mesh gap (invalid mesh = 0)',
          'color': 'Peak eligible contrast score per adapting color'}
WINDOW = 128
WARMUP = 12
INTERVAL = 4


def basis(x, names):
    """Grammar: variable, square, product or square root of absolute value."""
    columns = list(x.T)
    labels = list(names)
    for i, j in combinations_with_replacement(range(len(names)), 2):
        columns.append(x[:, i] * x[:, j])
        labels.append(names[i] + '²' if i == j else names[i] + '*' + names[j])
    for v, name in zip(x.T, names):
        columns.append(np.sqrt(np.abs(v)))
        labels.append('sqrt(abs(' + name + '))')
    return np.column_stack(columns), labels


def ensemble(x, y):
    """Bootstrap quadratic ridge regressors, stored as raw basis coefficients."""
    rng = np.random.default_rng(719)
    center = x.mean(0)
    scale = np.maximum(x.std(0), 1e-6)
    z = (x - center) / scale
    weights = []
    for _ in range(16):
        rows = rng.integers(len(y), size=len(y))
        a, b = z[rows], y[rows]
        mu = a.mean(0)
        a = a - mu
        w = np.linalg.solve(a.T @ a + 2 * np.eye(a.shape[1]), a.T @ (b - b.mean()))
        weights.append(np.r_[b.mean() - (center / scale + mu) @ w, w / scale])
    return np.array(weights)


def symbolic(x, y, labels):
    """Forward expression search with a BIC penalty, at most four terms."""
    design = np.column_stack([np.ones(len(y)), x])
    chosen = [0]
    def fit(cols):
        a = design[:, cols]
        w = np.linalg.lstsq(a, y, rcond=None)[0]
        mse = np.mean((a @ w - y)**2)
        return len(y)*np.log(max(mse, 1e-16)) + len(cols)*np.log(len(y)), w
    loss, coef = fit(chosen)
    for _ in range(4):
        score, j = min((fit(chosen+[j])[0], j)
                          for j in range(1, design.shape[1]) if j not in chosen)
        if score >= loss - 1e-9:
            break
        chosen.append(j)
        loss, coef = fit(chosen)
    expression = f'{coef[0]:.6g}'
    for j, w in zip(chosen[1:], coef[1:]):
        expression += (' + ' if w >= 0 else ' - ') + f'{abs(w):.6g}*{labels[j-1]}'
    return expression, chosen, coef


def train(name, batches):
    # Chronological holdout of entire jobs, never split sibling candidates.
    cut = len(batches) * 4 // 5
    count = sum(map(len, batches[:cut]))
    data = np.array([row for batch in batches for row in batch], dtype=float)
    x, labels = basis(data[:, :-1], FEATURES[name])
    y = data[:, -1]
    a, b = x[:count], y[:count]
    test = np.column_stack([np.ones(len(y)-count), x[count:]])
    formula, cols, coef = symbolic(a, b, labels)
    pred = test @ ensemble(a, b).T
    def mae(v):
        return float(np.mean(abs(y[count:] - v)))
    return dict(weights=ensemble(x, y).tolist(), formula=formula,
                terms=cols, coefficients=coef.tolist(), samples=len(y),
                holdout=len(test), baseline=mae(b.mean()), surrogate=mae(pred.mean(1)),
                symbolic=mae(test[:, cols] @ coef), target=TARGET[name])


def predict(name, model, features):
    x, _ = basis(np.asarray(features), FEATURES[name])
    w = np.asarray(model['weights'])
    preds = x @ w[:, 1:].T + w[:, 0]
    return preds.mean(1), preds.std(1)


def select_shapes(model, features, job):
    # Preserve a geometric control and reserve a slot for exploration.
    gap = np.asarray(features)[:, 0]
    order = np.argsort(-gap, kind='stable')
    if not model or len(gap) <= 4:
        return order[:4]
    mean, std = predict('shape', model, features)
    chosen = [int(order[0])]
    for priority in (mean + std, mean, std):
        remaining = np.setdiff1d(np.arange(len(gap)), chosen)
        if priority is std and job % 4 == 0:
            chosen.append(int(np.random.default_rng(job).choice(remaining)))
        else:
            chosen.append(int(remaining[priority[remaining].argmax()]))
    return chosen


def select_color(available, model, rgb, step):
    # A coprime stride spreads the warmup over the full RGB cube.
    if not model or step % 5 == 0:
        return min(available, key=lambda j: (j * 137) % ((len(rgb) + 63) // 64))
    ids = np.array(sorted(available))
    rows = ids[:, None] * 64 + np.arange(64)
    valid = rows < len(rgb)
    mean, std = predict('color', model, rgb[rows[valid]] / 255.)
    priority = np.full(rows.shape, -np.inf)
    priority[valid] = std if step % 5 == 1 else mean + std
    return int(ids[priority.max(1).argmax()])


def current(db, name):
    row = db.execute('SELECT model FROM learned WHERE name=?', (name,)).fetchone()
    return json.loads(row[0]) if row else None


def record(db, name, job, rows):
    if not rows:
        return
    data = np.asarray(rows, dtype=float)
    if (data.ndim != 2 or data.shape[1] != len(FEATURES[name])+1 or
            len(data) > (8 if name == 'shape' else 64) or
            not np.isfinite(data).all() or np.max(abs(data)) > 10000):
        raise ValueError('Invalid learning samples')
    db.execute('INSERT INTO samples(name,id,rows) VALUES(?,?,?)',
               (name, job, json.dumps(data.tolist(), allow_nan=False)))
    n = db.execute('SELECT count(*) FROM samples WHERE name=?', (name,)).fetchone()[0]
    if n < WARMUP or (n % INTERVAL and not (name == 'color' and db.execute(
            "SELECT count(n) FROM jobs WHERE name='color'").fetchone()[0] + 1 == (33**3+63)//64)):
        return
    latest = db.execute('SELECT rows FROM samples WHERE name=? ORDER BY seq DESC LIMIT ?',
                        (name, WINDOW)).fetchall()
    model = train(name, [json.loads(r[0]) for r in reversed(latest)])
    model['batches'] = n
    db.execute('INSERT OR REPLACE INTO learned VALUES(?,?)',
               (name, json.dumps(model, allow_nan=False)))

FEATURES.update({
    'thermal':['height','spread','steps','bare'],
    'water':['inward','lowerInward','straight','centerOut'],
    'lattice':['braces','bottom','top','unbraced'],
    'acoustic':['radius','depth','neck','tuningSpread'],
    'network':['chords','length','coverage','maxDegree'],
    'emergence':['birth','survival','birthZero','birthThree','surviveTwo'],
})
TARGET.update(dict(thermal='Heat per area',water='Captured fraction',
    lattice='Stiffness per length (unstable = 0)',acoustic='Mean absorption',
    network='Resilience score',emergence='Pattern score'))


def rule_features(numbers):
    rules=(np.asarray(numbers)*104729+7919) % (2**18)
    bits=(rules[...,None] >> np.arange(18)) & 1
    return np.stack([bits[...,:9].sum(-1),bits[...,9:].sum(-1),
                     bits[...,0],bits[...,3],bits[...,11]],axis=-1)


def select_rules(available,model,step):
    # Reserve every fifth job for ordinary enumeration. Never drop a rule.
    if not model or step%5==0:return min(available)
    ids=np.asarray(sorted(available)[:48])
    numbers=ids[:,None]*32+np.arange(32)
    mean,std=predict('emergence',model,rule_features(numbers.ravel()))
    priority=std if step%5==1 else mean+std
    return int(ids[priority.reshape(-1,32).max(axis=1).argmax()])
