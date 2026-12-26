"""Bounded, model-directed experiments on voxel inequalities."""
import json
import time
from itertools import islice
from conjectures import measure, shapes
from check_geometry import scan
from voxel_lab import samples

TACTICS = {
    'omega': 'omega',
    'rewrite': 'rw [rayIdentity]\n  omega',
    'lemma': 'have h := rayIdentity rs\n  omega',
}
TOOLS = {
    'layers': 'Separated square sheets joined by a column, many gaps',
    'enumerate': 'All connected polycubes through six cells',
    'grow': 'Seeded random growth and hidden-cube additions',
}


def sheets():
    for n in range(2, 10):
        for k in range(2, 11):
            yield tuple((x,y,z) for x in range(n) for y in range(n)
                        for z in range(2*k-1) if z%2 == 0 or x==y==0)


def experiment(tool,batch,expr):
    source = {'layers':sheets, 'enumerate':lambda:shapes(6),
              'grow':lambda:islice(samples(batch),512)}[tool]
    op,a,b = expr
    best = None
    for count,cells in enumerate(source(),1):
        r = measure(cells)
        rhs = a*r['footprint'] + b*r['gaps']
        margin = (r['area']-rhs)*(1 if op=='>=' else -1)
        if best is None or margin < best[0]:
            best = margin,cells,r,rhs
        if margin<0:
            break
    margin,cells,r,rhs = best
    if scan(cells)!=r:
        raise ValueError('Voxel check disagreement')
    summary = (f'{count} shapes. '+('Counterexample' if margin<0 else 'Closest case')+
               f": A={r['area']}, F={r['footprint']}, G={r['gaps']}, RHS={rhs}.")
    return summary,dict(cells=cells,**r) if margin<0 else None


def steps(db,latest=False):
    sql = 'SELECT id,batch,model,claim,action,result FROM research_steps ORDER BY id DESC'
    result=[dict(zip(('id','batch','model','claim','action','result'),row))
            for row in db.execute(sql+(' LIMIT 8' if latest else ''))]
    if not latest:
        inputs={i:json.loads(data) for i,data in db.execute('SELECT id,feedback FROM research_steps')}
        for item in result:
            item['feedback']=inputs[item['id']]
    return result


def enabled(db,lock):
    with lock:
        return not db.execute("SELECT 1 FROM settings WHERE name IN ('shape','conjecture') AND enabled=0").fetchone()


def feedback(db,key):
    from formal import source
    _,op,a,b = key.split()
    stmt=f'(rs : Rays) : area rs {op} {a} * footprint rs + {b} * extra rs'
    failed={}
    for i,code,log in db.execute('SELECT id,source,log FROM proof_attempts WHERE claim=? AND accepted=0 ORDER BY id',(key,)):
        for name,tactic in TACTICS.items():
            if code==source(stmt,tactic,True):
                failed[name]=f'Lean #{i} failed ({name}): '+log.split('error:')[-1].strip()[:380]
    return stmt,failed


def pick(ask,key,options,notes):
    menu = {str(i):k for i,k in enumerate(options)}
    prompt = ('Investigate '+key+' meaning A op a*F+b*G. F counts nonempty rays, G counts gaps. '
              'Known Lean lemma rayIdentity: A=2*F+2*G. Use feedback to choose one next action. '
              'Prefer a counterexample search after proof failure, then revise the inequality. '
              'After a successful experiment try rewrite. Return only JSON with the action ID as a string, e.g. {"op":"0"}.\n'
              + '\n'.join(notes[-6:])+'\nAvailable actions: '+json.dumps({i:k+' '+options[k] for i,k in menu.items()}))
    action = ask(prompt)['op']
    if type(action) in (int,str):
        action = menu.get(str(action),action)
    if not isinstance(action,str) or action not in options:
        raise ValueError('Unknown experiment action')
    return action


def investigate(db,lock,batch,ask,model):
    import formal as f
    with lock:
        known = {k:s for k,s in db.execute("SELECT id,status FROM claims WHERE id LIKE 'bound %'")}
        pending = [k for k,s in known.items() if s in ('Conjectured','Experimentally supported')]
        # Resume a disproven hypothesis if its revision was interrupted.
        last = db.execute('SELECT claim,action,result FROM research_steps ORDER BY id DESC LIMIT 1').fetchone()
    notes=[]
    key = pending[0] if pending else None
    if last and 'Counterexample:' in last[2] and known.get(last[0])=='Disproven':
        key=last[0]
        notes.append(last[2])
    used=set()
    for turn in range(6):
        if not enabled(db,lock):
            break
        revise = key is None or known[key]=='Disproven'
        if revise:
            opts={f'{side}{a}{b}':f'A {op} {a}*F + {b}*G'
                  for side,op in [('upper','<='),('lower','>=')]
                  for a in range(5) for b in range(5)
                  if (a,b) not in ((2,2),(0,0)) and f'bound {op} {a} {b}' not in known}
        else:
            _,op,a,b = key.split()
            expr=op,int(a),int(b)
            with lock:
                stmt,failed=feedback(db,key)
            opts={k:v for k,v in TOOLS.items() if k not in used}
            if used:
                opts.update({k:v for k,v in TACTICS.items() if k not in failed})
        if not opts:
            break
        f.runtime['message']='Choosing next experiment'
        context=notes+([] if revise else list(failed.values()))
        try:
            action=pick(ask,key or 'a new inequality',opts,context)
        except Exception as exc:
            f.runtime['ai']='Experiment request failed ('+type(exc).__name__+')'
            break
        f.runtime['ai']=model
        if not enabled(db,lock):
            break
        if revise:
            prior=key
            op='<=' if action.startswith('upper') else '>='
            a,b=action[-2:]
            key=f'bound {op} {a} {b}'
            result=opts[action]+(' revises '+prior if prior else ' proposed')
            known[key]='Conjectured'
            used.clear()
        elif action in TOOLS:
            used.add(action)
            result,witness=experiment(action,batch,expr)
            known[key]='Disproven' if witness else 'Experimentally supported'
        else:
            f.prove(db,lock,key,stmt,[TACTICS[action]],True)
            with lock:
                known[key]=db.execute('SELECT status FROM claims WHERE id=?',(key,)).fetchone()[0]
                result=feedback(db,key)[1].get(action,known[key])
        with lock,db:
            if revise:
                f.register(db,key,'shape',opts[action],model,batch,'Conjectured')
            elif action in TOOLS:
                db.execute('UPDATE claims SET status=?,batch=?,witness=? WHERE id=?',
                           (known[key],batch,json.dumps(witness) if witness else None,key))
            db.execute('INSERT INTO research_steps(batch,model,claim,action,result,created,feedback) VALUES(?,?,?,?,?,?,?)',
                       (batch,model,key,action,result,time.time(),json.dumps(context[-6:])))
        notes.append(f'{key} / {action}: {result}')
        if known[key]=='Formally proven':
            break
