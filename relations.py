"""Exact conjectures on connected unit cubes. No floating-point comparisons."""
from functools import lru_cache
from itertools import product, permutations, islice
from fractions import Fraction
from pathlib import Path
import json
import random
import numpy as np
from scipy import ndimage
from conjectures import measure, shapes, neighbors, normalize
from check_geometry import scan
from voxel_lab import samples

TOOLS={'small':'Every connected 6-cube shape up to translation',
       'shell':'Solid boxes, sealed shells, tunnels and openings',
       'growth':'Seeded random growth and hidden additions',
       'comb':'Stacked sheets, combs and hollow frames'}
NAMES={'G':'gaps','C':'graph cycles','H':'sealed air pockets','D':'degree-one cubes'}
LEAN=Path(__file__).with_name('proofs').joinpath('Contacts.lean').read_text()


def metrics(cells):
    r=measure(cells)
    s=set(cells)
    degree=[sum(q in s for q in neighbors(p)) for p in cells]
    e=sum(degree)//2
    dims=tuple(max(x)+1 for x in zip(*cells))
    # Flood the empty complement by face adjacency, starting outside the box.
    holes=0
    if r['gaps']:
        air=set(product(*(range(-1,n+1) for n in dims)))-s
        holes=-1
        while air:
            holes+=1
            stack=[air.pop()]
            while stack:
                for q in neighbors(stack.pop()):
                    if q in air:
                        air.remove(q)
                        stack.append(q)
    v=len(cells)
    x,y,z=map(len,r['views'])
    return dict(B=int(np.prod(dims)),S=int(len(set(dims))==1),V=v,E=e,C=e-v+1,H=holes,D=degree.count(1),A=r['area'],
                G=r['gaps'],F=x+y+z,X=x,Y=y,Z=z)


def verify(cells,r):
    # Independent dense measurements, including exterior air and graph degree.
    other=scan(cells)
    points=np.array(cells)
    mask=np.zeros(tuple(points.max(axis=0)+3),dtype=np.int8)
    mask[tuple((points+1).T)]=1
    cross=ndimage.generate_binary_structure(3,1).astype(np.int8)
    cross[1,1,1]=0
    degree=ndimage.convolve(mask,cross,mode='constant')[mask>0]
    e=int(degree.sum())//2
    x,y,z=map(len,other['views'])
    bounds=np.array(mask.shape)-2
    dense=dict(B=int(bounds.prod()),S=int(bounds.min()==bounds.max()),V=other['volume'],E=e,C=e-other['volume']+1,H=ndimage.label(mask==0)[1]-1,
               D=int((degree==1).sum()),A=other['area'],G=other['gaps'],
               F=other['footprint'],X=x,Y=y,Z=z)
    if dense!=r:
        raise ValueError('Voxel measurements disagree')


def families(tool,batch):
    if tool in TARGETS:
        yield from targeted(tool,batch)
    elif tool=='small':
        yield from (s for s in shapes(6) if len(s)==6)
    elif tool=='growth':
        yield from islice(samples(batch),160)
    elif tool=='shell':
        # A path joining the six face-neighbors of an empty central cell.
        axes=[(1,0,0),(0,1,0),(0,0,1),(-1,0,0),(0,-1,0),(0,0,-1)]
        bridges=[tuple(a+b for a,b in zip(p,q)) for p,q in zip(axes,axes[1:])]
        yield tuple(sorted(tuple(i+1 for i in p) for p in axes+bridges))
        yield from (s for i,s in enumerate(boxes()) if i not in (0,6))
    elif tool=='comb':
        for n in range(3,10):
            cube=tuple(product(range(n),repeat=3))
            yield tuple(p for p in cube if p[2]%2==0 or p[:2]==(0,0))
            yield tuple(p for p in cube if sum(i in (0,n-1) for i in p)>=2)
            yield tuple((x,y,0) for x,y in product(range(n),repeat=2) if y==0 or x%2==0)
            yield tuple(p for p in cube if sum(i%2 for i in p)<=1)
    else:
        raise ValueError('Unknown shape generator')


def boxes():
    for n in range(3,9):
        for height in (3,n+1):
            box=tuple(product(range(n),range(n),range(height)))
            yield box
            skin=tuple(p for p in box if min(p)==0 or p[0]==n-1 or p[1]==n-1 or p[2]==height-1)
            yield skin
            yield tuple(p for p in skin if p!=(1,1,0))
            yield tuple(p for p in box if p[:2]!=(1,1))
            yield tuple(p for p in box if not all(i%2 for i in p) or
                        p[0]==n-1 or p[1]==n-1 or p[2]==height-1)


TARGETS={'carve':'Remove interior cells from boxes, leaving the shell intact',
         'branch':'Grow branched shapes without closing a contact cycle',
         'stair':'Vary column heights over a full rectangular base'}

def targeted(tool,batch):
    rng=random.Random(batch)
    for _ in range(32):
        n,m,h=(rng.randint(3,7) for _ in range(3))
        if tool=='branch':
            cells={(0,0,0)}
            fringe=set(neighbors((0,0,0)))
            for _ in range(n*m):
                p=rng.choice(sorted(fringe))
                cells.add(p)
                fringe.update(neighbors(p))
                fringe={q for q in fringe-cells if sum(x in cells for x in neighbors(q))==1}
            yield normalize(cells)
        elif tool=='carve':
            density=rng.random()
            kept=set(p for p in product(range(n),range(m),range(h))
                        if min(p)==0 or any(x==d-1 for x,d in zip(p,(n,m,h))) or rng.random()<density)
            connected={(0,0,0)}
            stack=list(connected)
            while stack:
                for p in neighbors(stack.pop()):
                    if p in kept and p not in connected:
                        stack.append(p)
                        connected.add(p)
            yield tuple(sorted(connected))
        elif tool=='stair':
            yield tuple((x,y,z) for x,y in product(range(n),range(m)) for z in range(rng.randint(1,h)))
        else:raise ValueError(tool)


def ratios(r):
    return {'projection':Fraction(r['X']*r['Y']*r['Z'],r['V']**2),
            'compactness':Fraction(r['A']**3,r['V']**2),
            'shadow':Fraction(r['F']**3,r['V']**2)}


def holds(rule,r):
    kind,*p=rule
    if kind=='identity':
        x,y,z,a,b,c=p
        return r[x]==a*r[y]+b*r[z]+c
    if kind=='mod':
        x,y,m,k=p
        return (r[x]-k*r[y])%m==0
    if kind=='ratio':
        name,side,num,den=p
        value=ratios(r)[name]
        return value>=Fraction(num,den) if side=='min' else value<=Fraction(num,den)
    if kind=='equality':
        name,k,shape=p
        return (ratios(r)[name]==k)==(r['B']==r['V'] and (shape=='box' or bool(r['S'])))
    if kind=='implies':
        x,y=p
        return None if not r[x] else r[y]>0
    raise ValueError(kind)


@lru_cache(None)
def learn():
    train=[metrics(s) for s in shapes(5)]
    # Include sealed examples so implications about cavities are nonvacuous.
    # A 3x3x4 shell and a solid 3x3x3 cube.
    examples=list(islice(boxes(),7))
    train.extend(metrics(examples[i]) for i in (6,0))
    rules={}
    def add(rule,title):
        title=title.replace('1E mod','E mod').replace(' 1 V^2',' V^2')
        rules[json.dumps(rule,separators=(',',':'))]=(rule,title)
    for x,y,z in [('A','V','E'),('A','V','C'),('F','V','E'),('A','V','D')]:
        for a,b in product(range(-6,7),repeat=2):
            if not a or not b:continue
            c=train[0][x]-a*train[0][y]-b*train[0][z]
            rule=('identity',x,y,z,a,b,c)
            if all(holds(rule,r) for r in train):
                add(rule,f'{x} = {a}{y} {b:+d}{z}'+(f' {c:+d}' if c else ''))
    for x,y in [('A','V'),('A','E'),('A','C'),('F','G'),('D','E')]:
        for m in (2,3,4,5,6):
            for k in range(m):
                if k==0 and y!='V':continue
                rule=('mod',x,y,m,k)
                if all(holds(rule,r) for r in train):
                    add(rule,f'{x} mod {m} = '+(f'{k}{y} mod {m}' if k else '0'))
    for name,expr in [('projection','XYZ'),('compactness','A^3'),('shadow','F^3')]:
        values=[ratios(r)[name] for r in train]
        for side,sign,value in [('min','>=',min(values)),('max','<=',max(values))]:
            add(('ratio',name,side,value.numerator,value.denominator),f'{expr} {sign} {value} V^2')
        for shape in ('box','cube'):
            value=min(values)
            if value.denominator!=1:continue
            rule=('equality',name,value.numerator,shape)
            if all(holds(rule,r) for r in train):
                add(rule,f'{expr} = {value} V^2 exactly for a solid {shape}')
    for x,y in permutations(NAMES,2):
        rule=('implies',x,y)
        if any(r[x] for r in train) and all(holds(rule,r) is not False for r in train):
            add(rule,f'If there are {NAMES[x]}, there are {NAMES[y]}')
    return rules


def key(token):
    return 'relation '+token


def check_set(items,tool,batch):
    counts={t:0 for t in items}
    failures={}
    for cells in families(tool,batch):
        r=metrics(cells)
        verify(cells,r)
        for t,rule in items.items():
            if t in failures:continue
            ok=holds(rule,r)
            if ok is None:continue
            counts[t]+=1
            if not ok:
                failures[t]=dict(cells=cells,**r)
        if len(failures)==len(items):break
    return counts,failures


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS relation_checks(
        claim TEXT,tool TEXT,seed INTEGER,batch INTEGER,n INTEGER,
        PRIMARY KEY(claim,tool,seed))""")


def report(db):
    return {k:dict(checked=n,experiments=count) for k,n,count in db.execute(
        "SELECT claim,sum(n),count(*) FROM relation_checks GROUP BY claim")}


def challenge(db,lock,batch,tool):
    import formal as f
    seed=batch if tool=='growth' or tool in TARGETS else 0
    with lock:
        done={k for k, in db.execute("SELECT claim FROM relation_checks WHERE tool=? AND seed=?",(tool,seed))}
        done.update(k for k, in db.execute("SELECT id FROM claims WHERE status='Disproven'"))
    items={t:rule for t,(rule,_) in learn().items() if key(t) not in done}
    if not items:return {},{}
    counts,failures=check_set(items,tool,batch)
    with lock,db:
        for t,n in counts.items():
            k=key(t)
            f.register(db,k,'shape',learn()[t][1],'Voxel inference',batch,'Conjectured')
            db.execute('INSERT OR IGNORE INTO relation_checks VALUES(?,?,?,?,?)',(k,tool,seed,batch,n))
            if t in failures:
                db.execute("UPDATE claims SET status='Disproven',batch=?,witness=? WHERE id=?",
                           (batch,json.dumps(failures[t]),k))
            elif n:
                db.execute("UPDATE claims SET status='Experimentally supported' WHERE id=? AND status='Conjectured'",(k,))

    return counts,failures


def proof_spec(rule):
    # The bridge assumption states how three orthogonal ray families encode V.
    base='(rs : Rays) (V : Nat) (h : total occupied rs = 3 * V)'
    if rule==('identity','A','V','E',6,-2,0):
        return base+' : area rs + 2 * contacts rs = 6 * V'
    if rule==('identity','A','V','C',4,-2,2):
        return base+' (C : Nat) (hc : contacts rs + 1 = C + V) : area rs + 2 * C = 4 * V + 2'
    if rule[0]=='mod' and rule[1]=='A' and rule[2] in ('V','E'):
        _,_,y,m,k=rule
        rhs='V' if y=='V' else 'contacts rs'
        return base+f' : area rs % {m} = ({k} * {rhs}) % {m}'


PLANS={'count':'have c := contactCount rs\n  omega',
       'split':'have c := contactCount rs\n  have r := rayIdentity rs\n  omega'}


def explore(db,lock,batch,defer=False):
    import formal as f
    import investigations as inv
    active=lambda:inv.enabled(db,lock)
    for tool in TOOLS:
        if not active():return
        f.runtime['message']='Checking geometric relationships / '+tool
        challenge(db,lock,batch,tool)
    if defer:return
    with lock:
        supported={k for k, in db.execute("SELECT id FROM claims WHERE status='Experimentally supported'")}
    for token,(rule,title) in learn().items():
        stmt=proof_spec(rule)
        if stmt and key(token) in supported and active():
            f.prove(db,lock,key(token),stmt,list(PLANS.values()),'contacts')


def team_round(db,lock,batch,specialists):
    """Models choose the target and adversarial families without seeing answers."""
    import formal as f
    import research_team as team
    import investigations as inv
    active=lambda:inv.enabled(db,lock)
    with lock:
        open_keys={k for k, in db.execute("SELECT id FROM claims WHERE status='Experimentally supported'")}
    shortlist={t:title for t,(_,title) in learn().items() if key(t) in open_keys}
    if not shortlist:return
    with team.session(f.runtime,active) as switch:
        def choose(role,options,goal,notes):
            model=switch(role)
            f.runtime['message']=role+' / '+goal
            menu=list(options)
            prompt=(f'{role}. {goal}. A=exposed faces, V=cubes, E=shared faces, C=contact graph cycle rank, '
                    'X,Y,Z=projection areas, F=X+Y+Z. Choose one ID. Return only JSON {"op":"0"} with your ID. '
                    +json.dumps(dict(enumerate(options.values())))+' Feedback: '+str(notes))
            answer=f.suggest(prompt,model=model)['op']
            if str(answer) not in [str(i) for i in range(len(menu))]:
                raise ValueError('Invalid relationship selection')
            if not active():raise team.Paused()
            return menu[int(answer)]

        def record(role,token,action,outcome,notes):
            with lock,db:
                db.execute('INSERT INTO research_steps(batch,model,claim,action,result,created,feedback) '
                           "VALUES(?,?,?,?,?,strftime('%s','now'),?)",
                           (batch,team.ROLES[role],key(token),role+' / '+action,outcome,json.dumps(notes)))

        role='Explorer'
        focus=choose(role,shortlist,'Select a relationship to challenge',[])
        title=shortlist[focus]
        record(role,focus,'select',title,[])
        menu=TARGETS.copy()
        notes=[]
        for role in (['Explorer','Primary researcher','Independent reviewer'] if specialists else ['Explorer']):
            context=[] if role=='Independent reviewer' else notes.copy()
            tool=choose(role,menu,'Try to refute '+title,context)
            menu.pop(tool)
            counts,failures=challenge(db,lock,batch,tool)
            outcome=f"{title}. {counts.get(focus,0)} applicable checks. "
            if focus in failures:outcome+='Counterexample saved.'
            elif counts.get(focus):outcome+='No violation found.'
            else:outcome+='No qualifying cases.'
            record(role,focus,tool,outcome,context)
            notes.append(outcome)
            if focus in failures:break
        if not specialists:return
        candidates={t:title for t,(r,title) in learn().items() if proof_spec(r) and t in shortlist}
        if not candidates:return
        role='Proof specialist'
        token=choose(role,candidates,'Choose a statement for formal verification',[])
        stmt=proof_spec(learn()[token][0])
        plans=PLANS.copy()
        notes=[]
        while plans:
            plan=choose(role,plans,'Prove '+stmt+' using contactCount: area + 2*contacts = 2*total occupied',notes)
            f.prove(db,lock,key(token),stmt,[plans.pop(plan)],'contacts')
            with lock:
                row=db.execute('SELECT accepted,log FROM proof_attempts WHERE claim=? ORDER BY id DESC LIMIT 1',
                               (key(token),)).fetchone()
            if not row:return
            result='Formally proven' if row[0] else row[1][-400:]
            record(role,token,plan,candidates[token]+'. '+result,notes)
            if row[0]:break
            notes.append(result)
