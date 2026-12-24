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
    f.db.close()
    f.init(Path(folder))
    assert f.status()['color']['n']==64*33**3
    f.db.close()
top=[]
for i in range((17**3+63)//64):
    top=f.merge('color',top+f.m.colors(i,17)[1])
for r in json.loads((f.ROOT/'seed.json').read_text()):
    t=next(x for x in top if x['bin']==r['bin'])
    assert (r['a'],r['b'])==(t['a'],t['b']) and abs(r['score']-t['score'])<1e-10,(r,t)
print('PASS: leases, duplicate rejection, restart, mesh, all 12 original color leaders')
