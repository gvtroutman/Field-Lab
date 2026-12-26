"""Second-stage searches. Fixed comparisons, deterministic batches and separate scores."""
import json
import secrets
import time
import numpy as np
from scipy.ndimage import label
import modules as m
import research
from experiments import EXPERIMENTS

QUESTIONS = {
 'thermal':'Can a fin layout release 20% more heat than evenly spaced fins with the same material?',
 'water':'Can channels collect 70% of rainfall even when flow is restricted?',
 'lattice':'Can a frame keep the stiffness of a fully braced grid with 30% less bar length?',
 'acoustic':'Can a thinner tile beat an 80 mm reference across several sound resistances?',
 'network':'Can at least 90% of surviving pairs stay connected through four outages with at most eight extra links?',
 'color':'Can a color pair increase modeled contrast by 20% at three adaptation strengths?',
 'emergence':'Can one small pattern produce separated copies of itself in two successive cycles?',
 'shape':'Which new surfaces keep the same holes and geometry on six more rotated grids?'
}
# Independent of the original survey and its saved models.
def setup(db, enable):
    db.execute("""CREATE TABLE IF NOT EXISTS campaign(
        name TEXT PRIMARY KEY, batch INTEGER DEFAULT 0, tested INTEGER DEFAULT 0,
        lease TEXT, expiry REAL DEFAULT 0, best TEXT, latest TEXT)""")
    db.execute('UPDATE campaign SET expiry=0')
    if enable:
        db.executemany('INSERT OR IGNORE INTO campaign(name) VALUES(?)',[(n,) for n in QUESTIONS])


def state(db):
    return {name:dict(question=QUESTIONS[name],batch=j,tested=n,best=json.loads(best) if best else None,
                      latest=json.loads(last) if last else None,active=expiry>time.time())
            for name,j,n,best,last,expiry in db.execute('SELECT name,batch,tested,best,latest,expiry FROM campaign')}


def claim(db,name):
    row=db.execute('SELECT batch,expiry,best FROM campaign WHERE name=?',(name,)).fetchone()
    if not row or row[1]>time.time():return
    j,_,best=row
    job=dict(name=name,id=j,mission=True,lease=secrets.token_hex(16))
    if name=='shape':
        saved=db.execute('SELECT data FROM passes WHERE seed>=? ORDER BY rowid LIMIT 1 OFFSET ?',
                         (m.geo.V2_SEED,j)).fetchone()
        if not saved:return
        job['candidate']=json.loads(saved[0])
    elif name in research.BOUNDS:
        if best:
            job['parent']=json.loads(best)['genome']
        else:
            initial=json.loads(db.execute('SELECT data FROM leaders WHERE name=?',(name,)).fetchone()[0])
            if initial:job['parent']=research.genome(name,initial[0]).tolist()
    db.execute('UPDATE campaign SET lease=?,expiry=? WHERE name=?',(job['lease'],time.time()+120,name))
    return job


def finish(db,d,errors):
    name=d['name']
    row=db.execute('SELECT best FROM campaign WHERE name=? AND batch=? AND lease=?',
                   (name,d['id'],d['lease'])).fetchone()
    if not row:return False
    if 'error' in d:
        errors[name]=str(d['error'])[:300]
        db.execute('UPDATE settings SET enabled=0 WHERE name=?',(name,))
        db.execute('UPDATE campaign SET lease=NULL,expiry=0 WHERE name=?',(name,))
        return False
    n,result=d['result']
    result['batch']=d['id']
    last=json.dumps(result,allow_nan=False)
    best=row[0]
    if not best or result['score']>json.loads(best)['score']:best=last
    db.execute('UPDATE campaign SET batch=batch+1,tested=tested+?,best=?,latest=?,lease=NULL,expiry=0 WHERE name=?',
               (n,best,last,name))
    return True


def evaluate(name,v):
    if name=='thermal':
        # One fin on every other cell. Spread remaining material uniformly.
        total=int(v.sum())
        ref=np.zeros(12,int)
        ref[::2]=total//6
        ref[::2][:total%6]+=1
        settings=[.04,.08,.12]
        key='conductance'
    elif name=='acoustic':
        ref=np.array([5]*4+[65]*4+[15]*4)
        settings=[.35,.5,.65]
        key='resistance'
    else:
        ref=np.array(research.CONTROLS[name][1])
        settings,key={'water':([20,25,35],'capacity'),'lattice':([None,0,3],'load_site'),
                      'network':([2,3,4],'outages')}[name]
    def measure(g,x):
        result=EXPERIMENTS[name](None,0,g,**{key:x})
        if result is None:return None
        if name=='lattice':return float(result[0]) * (21+np.sqrt(2)*sum(g))
        if name=='network':return float(result[1]['connected'])
        return float(result[0])
    a=[measure(v,x) for x in settings]
    if None in a:return
    b=[measure(ref,x) for x in settings]
    ratio=min(x/y for x,y in zip(a,b))
    if name=='thermal':
        score=ratio-1.2
        text=f'{(ratio-1)*100:+.2f}% heat at equal material, weakest case'
    elif name=='lattice':
        saving=1-(21+np.sqrt(2)*sum(v))/(21+np.sqrt(2)*18)
        score=min(ratio-1,saving-.30)
        text=f'{saving:.1%} less bar length, {ratio:.1%} of reference stiffness at worst'
    elif name=='acoustic':
        depth=int(max(v[4:8]+v[8:]))
        score=min(min(x-y for x,y in zip(a,b))-1e-12,(80-depth)/80)
        text=f'{depth} mm deep, worst absorption change {min(x-y for x,y in zip(a,b)):+.4f}'
    else:
        score=min(a)-(.7 if name=='water' else .9)
        text=f'{min(a):.2%} minimum '+('capture' if name=='water' else 'connectivity')
    return dict(score=float(score),hit=bool(score>=0),summary=text,genome=v.tolist(),reference=ref.tolist(),
                parameter=key,settings=settings,scores=a,controls=b)


def engineering(name,rng,parent):
    lo,hi=map(np.array,research.BOUNDS[name])
    results=[]
    for i in range(24):
        v=rng.integers(lo,hi+1)
        if parent and (i%3 or i==0):
            v=np.array(parent) if i==0 else np.where(rng.random(len(v))<.16,v,parent)
        if name=='network':
            if not parent or (i and not i%3):
                v[:]=0
                v[rng.choice(len(v),8,replace=False)]=1
            while sum(v)>8:v[rng.choice(np.flatnonzero(v))]=0
        if name=='thermal':
            v=np.minimum(v,8)
            if not v.any():v[0]=1
            while sum(v)>54:v[rng.choice(np.flatnonzero(v))]-=1
        if name=='acoustic':v[4:8]=np.minimum(v[4:8],79-v[8:])
        result=evaluate(name,v)
        if result:results.append(result)
    if not results:
        return 25,evaluate(name,np.ones(len(lo),int))
    return 24,max(results,key=lambda r:r['score'])


def colors(rng):
    # Full 8-bit channels instead of the completed 33-level grid.
    rgb=rng.integers(256,size=(2,3,8192))
    r,g,b=((rgb/255)**2.4).transpose(1,0,2)
    l,middle,s=.314*r+.640*g+.046*b,.155*r+.758*g+.087*b,.018*r+.109*g+.873*b
    x,y=m.xy(l[1],middle[1],s[1])
    c=np.hypot(x,y)
    values=[]
    for k in (.25,.5,.75):
        u,v=m.xy(*(z[1]*((1-k)+k*.5/(.25+z[0])) for z in (l,middle,s)))
        values.append((u*x+v*y)/np.maximum(c,1e-12)**2-1)
    worst=np.min(values,axis=0)
    i=int(np.where(c>=.12,worst,-np.inf).argmax())
    a,b=['#%02x%02x%02x'%tuple(t) for t in rgb[:,:,i]]
    return len(c),dict(score=float(worst[i]),hit=bool(worst[i]>=.2),summary=f'{a} then {b} · minimum modeled gain {worst[i]:.1%}',
                       pair=[a,b],strength=[.25,.5,.75],gains=[float(v[i]) for v in values])


def copies(grid,seed):
    parts,n=label(grid,np.ones((3,3)))
    if n<2 or grid.sum()!=n*seed.sum():return 0
    for k in range(1,n+1):
        i,j=np.where(parts==k)
        if not np.array_equal(grid[i.min():i.max()+1,j.min():j.max()+1],seed):return 0
    return n


def rules(rng):
    # Empty margin exceeds the 16-step light cone. B0 is excluded.
    seed=np.array([[1,1],[1,0]]) if rng.random()<.5 else np.array([[1,1,1],[0,1,0]])
    ids=rng.integers(1,2**17,64)*2
    bits=(ids[:,None]>>np.arange(18))&1
    grid=np.zeros((len(ids),39,39),np.int8)
    grid[:,18:20,18:18+seed.shape[1]]=seed
    best=dict(score=0,hit=False,summary='No exact copies in this batch',seed=seed.tolist())
    first={}
    for step in range(1,17):
        rows=grid+np.roll(grid,1,1)+np.roll(grid,-1,1)
        neighbors=rows+np.roll(rows,1,2)+np.roll(rows,-1,2)-grid
        grid=bits[np.arange(len(ids))[:,None,None],neighbors+9*grid].astype(np.int8)
        counts=grid.sum((1,2))
        for i in np.flatnonzero((counts>=2*seed.sum())&(counts%seed.sum()==0)&(counts<=64*seed.sum())):
            if step>8 and (i,step//2) not in first:continue
            n=copies(grid[i],seed)
            if not n:continue
            first[i,step]=n
            hit=step%2==0 and n>=2*first.get((i,step//2),999)
            score=int(hit)*100+n
            if score>best['score']:
                rule='B'+''.join(map(str,np.flatnonzero(bits[i,:9])))+'/S'+''.join(map(str,np.flatnonzero(bits[i,9:])))
                best=dict(score=score,hit=hit,summary=f'{rule} · {n} copies at step {step}',seed=seed.tolist(),
                          rule=rule,step=step,prior=first.get((i,step//2)) if step%2==0 else None,
                          live=np.argwhere(grid[i]).tolist())
    return len(ids),best


def compute(job):
    name=job['name']
    rng=np.random.default_rng([88173,list(QUESTIONS).index(name),job['id']])
    if name=='color':return colors(rng)
    if name=='emergence':return rules(rng)
    if name!='shape':return engineering(name,rng,job.get('parent'))
    r=job['candidate']
    params=m.geo.parameters(r['seed'],r['index'])
    checks=[]
    for n in (64,76,80,92,96,104):
        rot=m.geo.Rotation.random(random_state=rng).as_matrix().astype('f')
        offset=(rng.uniform(-.5,.5,3)*2.84/(n-1)).astype('f')
        mesh=m.geo.surface(params,n,(rot,offset))
        ok=mesh is not None and m.geo.genus(*mesh)==r['handles'] and m.geo.manifold(*mesh) is not None
        drift=float(np.linalg.norm(m.geo.descriptor(*mesh)-r['sig'])) if ok else None
        checks.append(dict(grid=n,drift=drift,passed=bool(ok and drift<=.2)))
    hits=sum(c['passed'] for c in checks)
    return 1,dict(score=hits+r['score']/100,hit=hits==6,summary=f"{r['family']} · {hits}/6 extra grids passed",
                  seed=r['seed'],index=r['index'],checks=checks)
