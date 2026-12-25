"""Adaptive CPU searches, persistent proposals and model sensitivity checks."""
from functools import lru_cache
from itertools import combinations
import json
import numpy as np
import experiments as exp
import learning

BOUNDS = {
    'thermal': ([0]*12, [9]*12),
    'water': ([-1]*130, [1]*130),
    'lattice': ([0]*18, [1]*18),
    'acoustic': ([2]*4+[20]*4+[3]*4, [8]*4+[100]*4+[30]*4),
    'network': ([0]*54, [1]*54),
}
CHORDS = [(i,j) for i,j in combinations(range(12),2) if 1<j-i<11]
DIAGONALS = [(i,j) for i,j in combinations(range(16),2)
             if j//4-i//4==1 and abs(i%4-j%4)==1]
# Control designs and a separate condition never used to select parents.
CONTROLS = {
    'thermal': ('Flat plate', [0]*12, 'Half the surface conductance'),
    'water': ('Straight channels', [0]*130, 'Channel capacity reduced from 35 to 20'),
    'lattice': ('Fully braced grid', [1]*18, 'Loads concentrated at the upper right'),
    'acoustic': ('Four identical cavities', [5]*4+[60]*4+[15]*4, 'Resistance reduced from 0.5 to 0.35'),
    'network': ('Ring without chords', [0]*54, 'Three simultaneous site outages'),
    'emergence': ('Conway Life', [int(i in (3,11,12)) for i in range(18)], 'Three new starting grids'),
}


def genome(name, row):
    p = row['params']
    if name == 'thermal':
        values = p['heights']
    elif name == 'water':
        values = row['view']
    elif name == 'acoustic':
        values = p['radius']+p['depth']+p['neck']
    elif name == 'emergence':
        values = [i in p['birth'] for i in range(9)]+[i in p['survival'] for i in range(9)]
    else:
        edges = set(map(tuple,row['view']))
        values = [edge in edges for edge in (CHORDS if name=='network' else DIAGONALS)]
    return np.asarray(values,dtype=int).ravel()


def canonical(name, v):
    if name=='acoustic':
        # Swapping equal-area cavities leaves the model unchanged.
        v = np.array(sorted(map(tuple,v.reshape(3,4).T))).T.ravel()
    return v.astype(np.int8).tobytes()


def evaluate(name, design, test=False):
    return exp.EXPERIMENTS[name](None,0,np.asarray(design,dtype=int),test)


@lru_cache(None)
def reference(name):
    label, control, condition = CONTROLS[name]
    return dict(label=label, condition=condition,
                score=float(evaluate(name,control)[0]),
                retest=float(evaluate(name,control,True)[0]))


def check(name, row):
    if 'check' not in row:
        base = reference(name)
        alt = float(evaluate(name,genome(name,row),True)[0])
        row['check'] = dict(baseline=base['score'],retest=alt,control=base['retest'],
                            improved=bool(alt>base['retest'] and row['score']>base['score']))


def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS memory(
        name TEXT PRIMARY KEY, stale INTEGER DEFAULT 0, batches INTEGER DEFAULT 0,
        guided INTEGER DEFAULT 0, skipped INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS proposals(
        name TEXT, job INTEGER, slot INTEGER, design BLOB, origin TEXT,
        PRIMARY KEY(name,job,slot), UNIQUE(name,design));
    CREATE TABLE IF NOT EXISTS cohorts(
        name TEXT, job INTEGER, parents TEXT, PRIMARY KEY(name,job));
    CREATE TABLE IF NOT EXISTS methods(
        name TEXT, method TEXT, tries INTEGER, best REAL, PRIMARY KEY(name,method));
    CREATE TABLE IF NOT EXISTS duels(name TEXT, job INTEGER, learned INTEGER, plain INTEGER, PRIMARY KEY(name,job));
    """)
    for name in BOUNDS:
        if db.execute('SELECT 1 FROM methods WHERE name=?',(name,)).fetchone():continue
        for job,n,data in db.execute('SELECT id,n,results FROM jobs WHERE name=? AND n IS NOT NULL',(name,)).fetchall():
            credit(db,name,job,n,json.loads(data))
    for name in BOUNDS:
        if db.execute('SELECT 1 FROM memory WHERE name=?',(name,)).fetchone():
            continue
        db.execute('INSERT INTO memory(name) VALUES(?)',(name,))
        # Earlier versions saved only shortlists. Import all recoverable designs.
        for job, data in db.execute('SELECT id,results FROM jobs WHERE name=? AND n IS NOT NULL',(name,)):
            for r in json.loads(data):
                db.execute('INSERT OR IGNORE INTO proposals VALUES(?,?,?,?,?)',
                           (name,job,r['index'],canonical(name,genome(name,r)),'legacy'))


def propose(name, rng, parents, guided, stale):
    lo, hi = map(np.array,BOUNDS[name])
    if not guided:
        if name!='network':
            return rng.integers(lo,hi+1), 'explore'
        v = np.zeros(54,int)
        v[rng.choice(54,rng.integers(2,9),replace=False)] = 1
        return v, 'explore'
    a = int(rng.integers(min(4,len(parents))))
    b = (a+int(rng.integers(1,len(parents)))) % len(parents) if len(parents)>1 else a
    v = np.where(rng.random(len(lo))<.65, parents[a],parents[b])
    mask = rng.random(len(v)) < min(.35,.07+.01*stale)
    mask[rng.integers(len(v))] = True
    v[mask] = rng.integers(lo[mask],hi[mask]+1)
    if name=='network':
        count = int(v.sum())
        if count>8:
            v[rng.choice(np.flatnonzero(v),count-8,replace=False)] = 0
        if count<2:
            v[rng.choice(np.flatnonzero(1-v),2-count,replace=False)] = 1
    return v, f'{a}+{b}'


def plan(db,name,j,leaders,model=None):
    # A lease retry reuses exactly the same inputs even after the leaders change.
    saved = db.execute('SELECT parents FROM cohorts WHERE name=? AND job=?',(name,j)).fetchone()
    if saved:
        rows = db.execute('SELECT design,origin FROM proposals WHERE name=? AND job=? ORDER BY slot',(name,j))
        return dict(parents=json.loads(saved[0]), designs=[
            [np.frombuffer(blob,np.int8).tolist(),origin] for blob,origin in rows])
    stale = db.execute('SELECT stale FROM memory WHERE name=?',(name,)).fetchone()[0]
    rng = np.random.default_rng(870000000+j)
    parents = [genome(name,r) for r in leaders]
    source = [[r['seed'],r['index'],v.tolist()] for r,v in zip(leaders,parents)]
    db.execute('INSERT INTO cohorts VALUES(?,?,?)',(name,j,json.dumps(source)))
    designs = []
    skipped = 0
    for slot in range(exp.BATCH):
        for attempt in range(2048):
            guided = bool(parents) and slot < max(8,26-stale) and attempt<6
            draws=4 if model and slot%4 and attempt<3 else 1
            options=[propose(name,rng,parents,guided,stale) for _ in range(draws)]
            v,origin=choose(name,options,model,slot)
            blob = canonical(name,v)
            if db.execute('INSERT OR IGNORE INTO proposals VALUES(?,?,?,?,?)',
                          (name,j,slot,blob,origin)).rowcount:
                designs.append([np.frombuffer(blob,np.int8).tolist(),origin])
                break
            skipped += 1
        else:
            raise RuntimeError('No unseen design found')
    db.execute('UPDATE memory SET skipped=skipped+? WHERE name=?',(skipped,name))
    return dict(parents=source,designs=designs)


def run(name,j,plan,samples=None):
    parents = plan['parents']
    bank = np.array([p[2] for p in parents])
    lo,hi = map(np.array,BOUNDS[name])
    rows = []
    for i,(v,origin) in enumerate(plan['designs']):
        result = evaluate(name,v)
        if samples is not None:
            samples.append([*map(float,features(name,v)),float(result[0]) if result else 0.])
        if result is None:
            continue
        score,params,view = result
        novelty = float(np.min(np.mean(abs(bank-v)/(hi-lo),axis=1))) if parents else None
        lineage = [] if origin=='explore' else [parents[int(k)][:2] for k in origin.split('+')]
        rows.append(dict(seed=320000000+j,index=i,score=float(score),params=params,
                         view=np.asarray(view).round(4).tolist(),parents=lineage,novelty=novelty))
    rows.sort(key=lambda r:(-r['score'],r['index']))
    selected = rows[:3]
    if parents and len(rows)>3:
        # An additional high-diversity candidate competes for a parent slot.
        selected.append(max(rows[3:],key=lambda r:r['novelty']))
    return exp.BATCH,selected


def record(db,name,j,improved):
    guided = db.execute("SELECT count(*) FROM proposals WHERE name=? AND job=? AND origin!='explore'",
                        (name,j)).fetchone()[0]
    db.execute('UPDATE memory SET stale=CASE WHEN ? THEN 0 ELSE stale+1 END, '
               'batches=batches+1,guided=guided+? WHERE name=?',(improved,guided,name))


def stats(db,name):
    stale,batches,guided,skipped = db.execute(
        'SELECT stale,batches,guided,skipped FROM memory WHERE name=?',(name,)).fetchone()
    return dict(stale=stale,batches=batches,guided=guided,skipped=skipped)

def features(name,v):
    v=np.asarray(v,dtype=float)
    if name=='thermal':
        return [v.mean(),v.std(),abs(np.diff(v)).mean(),(v==0).mean()]
    if name=='water':
        a=v.reshape(10,13)
        inward=a*np.sign(6-np.arange(13))
        return [inward.mean(),inward[-3:].mean(),(a==0).mean(),(inward[:,5:8]<0).mean()]
    if name=='lattice':
        cells=np.zeros((3,3))
        for bit,(a,b) in zip(v,DIAGONALS):
            cells[a//4,min(a%4,b%4)]+=bit
        return [v.sum(),cells[0].sum(),cells[-1].sum(),(cells==0).sum()]
    if name=='acoustic':
        r,d,n=v.reshape(3,4)
        return [r.mean(),d.mean(),n.mean(),(r/np.sqrt(d*(n+1.7*r))).std()]
    if name=='network':
        degree=np.zeros(12)
        length=0
        for k in np.flatnonzero(v):
            i,j=CHORDS[k]
            degree[[i,j]]+=1
            length+=2*np.sin(np.pi*(j-i)/12)
        return [v.sum(),length,(degree>0).sum(),degree.max()]
    raise ValueError(name)


def choose(name,options,model,slot):
    # Alternate exploitation, disagreement and unfiltered draws.
    if len(options)==1:return options[0]
    mean,std=learning.predict(name,model,[features(name,v) for v,_ in options])
    priority=std if slot%4==1 else mean+std
    return options[int(np.argmax(priority))]


def climbing(name,j):
    return name in BOUNDS and j>=exp.LIMIT


def method(j):
    if j<exp.LIMIT:return 'broad'
    return 'climb' if j%2==0 else 'polish'


def credit(db,name,j,n,items):
    """Running total of tries and best score for each search method."""
    best=max([r['score'] for r in items],default=0.)
    db.execute('INSERT INTO methods VALUES(?,?,?,?) ON CONFLICT(name,method) DO UPDATE SET '
               'tries=tries+excluded.tries,best=max(best,excluded.best)',(name,method(j),n,best))


def methods(db,name):
    return {k:dict(tries=n,best=b) for k,n,b in db.execute('SELECT method,tries,best FROM methods WHERE name=?',(name,))}


def climb_start(db,name,j,leaders):
    """Even jobs start from nothing, so they compare fairly. Odd jobs polish a saved leader."""
    row=db.execute('SELECT parents FROM cohorts WHERE name=? AND job=?',(name,j)).fetchone()
    if row:return json.loads(row[0])
    start=None
    if method(j)=='polish' and leaders:
        start=genome(name,leaders[(j-exp.LIMIT)//2 % len(leaders)]).tolist()
    db.execute('INSERT INTO cohorts VALUES(?,?,?)',(name,j,json.dumps(start)))
    return start


def climb(name,j,start,tries=exp.TRIES):
    """Change one or two parameters at a time and keep anything at least as good. Restart when stuck."""
    rng=np.random.default_rng(880000000+j)
    lo,hi=map(np.array,BOUNDS[name])
    patience=max(400,7*len(lo))
    used=0
    peaks={}
    def test(v):
        result=evaluate(name,v)
        return float(result[0]) if result else 0.
    while used<tries:
        v=np.array(start) if start is not None and used==0 else propose(name,rng,[],False,0)[0]
        score=test(v)
        used+=1
        stuck=0
        while used<tries and stuck<patience:
            w=v.copy()
            k=rng.integers(len(v),size=int(rng.integers(1,3)))
            w[k]=rng.integers(lo[k],hi[k]+1)
            stuck+=1
            if (w==v).all() or (name=='network' and not 2<=w.sum()<=8):continue
            other=test(w)
            used+=1
            if other>score+1e-13:stuck=0
            if other>=score:v,score=w,other
        if score>0:peaks[canonical(name,v)]=(score,used,v)
    rows=[]
    for score,index,v in sorted(peaks.values(),key=lambda p:-p[0])[:4]:
        value,params,view=evaluate(name,v)
        rows.append(dict(seed=330000000+j,index=index,score=float(value),params=params,
                         view=np.asarray(view).round(4).tolist(),parents=[],novelty=None,method=method(j)))
    return used,rows


def duel(db,name):
    """Paired comparison on the same candidate pools. Learning must earn its place."""
    rows=np.array(db.execute('SELECT learned,plain FROM duels WHERE name=?',(name,)).fetchall(),float).reshape(-1,2)
    if not len(rows):return dict(jobs=0,use='plain')
    gap=rows[:,0]-rows[:,1]
    error=float(gap.std()/np.sqrt(len(gap)))
    use='learned' if len(gap)>=100 and gap.mean()>2*error else 'plain'
    return dict(jobs=len(gap),learned=float(rows[:,0].mean()),plain=float(rows[:,1].mean()),
                difference=float(gap.mean()),error=error,use=use)
