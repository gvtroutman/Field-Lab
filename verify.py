import field as f
from pathlib import Path
import tempfile,json
with tempfile.TemporaryDirectory() as folder:
    f.init(Path(folder))
    with f.db:
        a=f.claim('A')
        b=f.claim('B')
        assert a['name']=='shape' and b['name']=='color'
        f.db.execute('UPDATE jobs SET until=0 WHERE name="shape"')
        pending=[f.claim('D') for _ in f.m.experiments.MODULES]
        voxel=f.claim('V')
        assert voxel['name']=='conjecture'
        assert [f.claim('M')['name'] for _ in f.open_math.NAMES]==list(f.open_math.NAMES)
        f.db.execute("UPDATE settings SET enabled=0 WHERE name IN ('cavities','no3','heilbronn')")
        c=f.claim('C')
        assert c['id']==a['id'] and c['lease']!=a['lease']
        assert not f.finish(a)
        c['result']=f.m.shapes(0)
        assert f.finish(c) and not f.finish(c)
        assert f.status()['shape']['n']==48
        r=f.leaders('shape')[0]
        assert f.m.model(r['seed'],r['index']).is_volume
        assert f.m.preview(r['seed'],r['index']).startswith(b'\x89PNG')
        b['result']=f.m.colors(0)
        assert f.finish(b)
        saved={}
        for name,(run,limit) in f.m.experiments.MODULES.items():
            job=pending.pop(0)
            assert job['name']==name and job['id']==0
            job['result']=f.compute(job)
            assert job['result']==f.compute(job)
            assert f.finish(job)
            saved[name]=f.leaders(name)
            assert len(saved[name])==3
            assert saved[name]==f.merge(name,saved[name]*2)
            last=run(limit-1)
            assert last[0]==32 and last[1]!=saved[name]
            assert all(0<=r['score']<=1 for r in saved[name]+last[1])
            f.db.execute('UPDATE settings SET enabled=0 WHERE name=?',(name,))
        assert [f.claim('D')['name'] for _ in range(2)]==['color','shape']
    f.db.close()
    f.init(Path(folder))
    assert f.status()['color']['n']==64*33**3
    for name,rows in saved.items():
        info=f.status()[name]
        assert info['n']==32 and info['top']==rows and not info['on']
    print('PASS: six new simulations, replay, rankings, pause and persistence')
    f.db.close()
top=[]
for i in range((17**3+63)//64):
    top=f.merge('color',top+f.m.colors(i,17)[1])
for r in json.loads((f.ROOT/'seed.json').read_text()):
    t=next(x for x in top if x['bin']==r['bin'])
    assert (r['a'],r['b'])==(t['a'],t['b']) and abs(r['score']-t['score'])<1e-10,(r,t)
print('PASS: leases, duplicate rejection, restart, mesh, all 12 original color leaders')

# Each adaptive lab must replay persisted proposals and avoid exact duplicates.
with tempfile.TemporaryDirectory() as folder:
    f.init(Path(folder))
    try:
        for name in f.research.BOUNDS:
            previous=[]
            for j in range(5):
                with f.db:
                    plan=f.research.plan(f.db,name,j,previous)
                    batch=f.research.run(name,j,plan)
                    assert plan==f.research.plan(f.db,name,j,[])
                    if j:
                        assert any(origin!='explore' for _,origin in plan['designs'])
                        assert any(row['novelty']>0 for row in batch[1])
                    for row in batch[1]:
                        f.research.check(name,row)
                        v=f.research.genome(name,row)
                        assert v.tolist()==plan['designs'][row['index']][0]
                        assert abs(row['score']-f.research.evaluate(name,v)[0])<1e-10
                    previous=f.merge(name,previous+batch[1])
                    f.research.record(f.db,name,j,False)
            assert len(previous)==12
            assert f.db.execute('SELECT count(DISTINCT design) FROM proposals WHERE name=?',(name,)).fetchone()[0]==160
            assert f.research.stats(f.db,name)['stale']==5
        f.db.close()
        f.init(Path(folder))
        assert plan==f.research.plan(f.db,name,j,[])
        assert f.research.stats(f.db,name)['batches']==5
        print('PASS: adaptive batches, crossover, design replay, controls, novelty, persistent deduplication')
    finally:
        f.db.close()
