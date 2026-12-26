"""Replay evenly spaced completed jobs on a stopped coordinator or database copy."""
import field
import learning
import research
import json
from pathlib import Path


def replay(db):
    for name in field.m.MODULES:
        if db.execute('SELECT 1 FROM samples WHERE name=?',(name,)).fetchone():continue
        ids=[r[0] for r in db.execute('SELECT id FROM jobs WHERE name=? AND n IS NOT NULL ORDER BY id',(name,))]
        if name=='shape':
            ids=[j for j, in db.execute("SELECT id FROM jobs WHERE name='shape' AND json_extract(results,'$[0].version')=2 ORDER BY id")]
        if name in research.BOUNDS:
            saved={p[0] for p in db.execute('SELECT job FROM cohorts WHERE name=?',(name,))}
            ids=[j for j in ids if j in saved]
        if len(ids)<16:continue
        with db:
            for k in range(16):
                j=ids[k*(len(ids)-1)//15]
                job=dict(name=name,id=j)
                if name in research.BOUNDS:job['plan']=research.plan(db,name,j,[])
                field.compute(job)
                learning.record(db,name,j,job['samples'])
        print(name,field.status()[name]['observed'],flush=True)


if __name__=='__main__':
    import sys
    folder=Path(sys.argv[1])
    if not (folder/'research.sqlite').is_file():raise SystemExit('Existing offline database required')
    field.init(folder)
    try:replay(field.db)
    finally:field.db.close()
