"""Fixed sensitivity panels. Results never feed back into candidate selection."""
import numpy as np
import research
from experiments import EXPERIMENTS

# Parameter, display name, settings, index of original and standard retest.
PANELS = {
    'thermal': ('conductance', 'Surface conductance', (.02, .04, .06, .08, .12), 3, 1),
    'water': ('capacity', 'Channel capacity', (10, 15, 20, 25, 35, 45), 4, 2),
    'lattice': ('load_site', 'Top load', (None, 0, 1, 2, 3), 0, 4),
    'acoustic': ('resistance', 'Resistance', (.2, .35, .5, .65, .8), 2, 1),
    'network': ('outages', 'Failed sites', (1, 2, 3, 4, 5), 1, 2),
    'emergence': ('grid_seed', 'Grid seed', (42, 913, 1709, 2671, 3911, 5237), 0, 1),
}


def design(name, row):
    values = research.genome(name, row)
    lo, hi = research.BOUNDS.get(name, ([0]*18, [1]*18))
    if values.shape != (len(lo),) or np.any(values < lo) or np.any(values > hi):
        raise ValueError('Invalid design')
    return values


def compare(name, a, b):
    return evaluate_panel(name, {'A': design(name, a), 'B': design(name, b)})


def evaluate_panel(name, candidates):
    param, label, settings, original, retest = PANELS[name]
    control, baseline, _ = research.CONTROLS[name]
    designs = dict(candidates, control=np.array(baseline))
    rows = []
    for i, value in enumerate(settings):
        role = 'original' if i == original else 'retest' if i == retest else 'additional'
        setting = str(value)
        if name == 'lattice':
            setting = 'Spread' if value is None else f'Site {value+1}'
        row = dict(value=value, setting=setting, role=role)
        for key, genome in designs.items():
            result = EXPERIMENTS[name](None, 0, genome, **{param: value})
            if result is None or not np.isfinite(result[0]):
                raise ValueError('Invalid simulation')
            row[key] = float(result[0])
        rows.append(row)
    return dict(parameter=param, label=label, control=control, rows=rows)


def screen(name, leaders, archived):
    # Preserve the first representative so current ranks take precedence.
    unique = set()
    records = []
    genomes = {}
    for source, group in [('shortlist', leaders), ('archive', archived)]:
        for rank, row in enumerate(group, 1):
            genome = design(name, row)
            key = research.canonical(name, genome)
            if key in unique:
                continue
            unique.add(key)
            code = ('S' if source == 'shortlist' else 'F') + str(rank)
            records.append(dict(code=code, source=source, rank=rank, candidate=row))
            genomes[code] = genome
    panel = evaluate_panel(name, genomes)
    return dict(lab=name, candidates=records, panel=panel,
                shortlist=len(leaders), frontier=len(archived))
