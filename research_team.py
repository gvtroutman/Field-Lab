"""Serial LM Studio scheduling and independent review for voxel claims."""
import json
import time
from contextlib import contextmanager
from urllib.request import Request, build_opener, ProxyHandler
import investigations as inv

ROLES = {
    'Explorer':'qwen3.5-9b-deepseek-v4-flash',
    'Primary researcher':'qwen3.6-27b',
    'Independent reviewer':'gemma-4-31b-it',
    'Proof specialist':'qwen3-coder-30b-a3b-instruct',
}
BASE=ROLES['Explorer']


def request(path,payload=None):
    import formal as f
    if not f.validate_endpoint() or not f.AI.endswith('/v1'):
        raise ValueError('Model management requires the pinned LM Studio endpoint')
    req=Request(f.AI[:-3]+'/api/v1/models'+path,
                None if payload is None else json.dumps(payload).encode(),
                {'Content-Type':'application/json'})
    with build_opener(ProxyHandler({}),f.NoRedirect()).open(req,timeout=150) as r:
        return json.load(r)


def inventory():
    models=request('')['models']
    return {i['id']:(m['key'],i['config']['context_length'])
            for m in models for i in m['loaded_instances']}


class Paused(Exception):
    pass


@contextmanager
def session(runtime,enabled):
    current=inventory()
    if set(current)!={BASE} or current[BASE][0]!=BASE:
        raise RuntimeError('Expected the explorer alone. Leaving the server unchanged.')
    original=current[BASE][1]
    owned=BASE
    def switch(role):
        nonlocal owned
        if not enabled():
            raise Paused()
        target=ROLES[role]
        runtime['role']=role
        if owned!=target:
            active=inventory()
            if set(active)!={owned} or active[owned][0]!=owned or (owned==BASE and active!=current):
                raise RuntimeError('LM Studio changed during research')
            runtime['message']='Loading '+target
            request('/unload',dict(instance_id=owned))
            owned=None
            if inventory():
                raise RuntimeError('LM Studio in use')
            result=request('/load',dict(model=target,context_length=4096))
            owned=result['instance_id']
            if owned!=target:
                raise RuntimeError('Unexpected model instance')
        runtime['ai']=target
        if not enabled():
            raise Paused()
        return target
    try:
        yield switch
    finally:
        runtime['role']='Restoring explorer'
        try:
            if owned!=BASE:
                active=inventory()
                if owned and owned in active and active[owned][0]==owned:
                    request('/unload',dict(instance_id=owned))
                if not inventory():
                    request('/load',dict(model=BASE,context_length=original))
                if inventory().get(BASE)!=(BASE,original):
                    raise RuntimeError('Explorer restore incomplete')
            runtime['ai']=BASE
        finally:
            runtime['role']=''


def remaining(known):
    return {f'{side}{a}{b}':f'bound {op} {a} {b}'
            for side,op in [('upper','<='),('lower','>=')]
            for a in range(5) for b in range(5)
            if (a,b) not in ((2,2),(0,0)) and f'bound {op} {a} {b}' not in known}


def compatible(options,examples):
    def passes(key):
        _,op,a,b=key.split()
        for r in examples:
            rhs=int(a)*r['footprint']+int(b)*r['gaps']
            if (r['area']>rhs if op=='<=' else r['area']<rhs):
                return False
        return True
    return {action:key for action,key in options.items() if passes(key)}


def run(db,lock,batch,specialists=True):
    import formal as f
    enabled=lambda:inv.enabled(db,lock)
    with lock:
        known=dict(db.execute("SELECT id,status FROM claims WHERE id LIKE 'bound %'"))
        pending=[k for k,v in known.items() if v in ('Conjectured','Experimentally supported')]
        history=list(db.execute("SELECT claim,result FROM research_steps ORDER BY id DESC LIMIT 3"))
    options=remaining(known)
    if not pending and not options:
        f.runtime['ai']='Voxel bound family exhausted'
        return
    notes=[k+': '+v for k,v in reversed(history)]
    def record(role,key,action,result,context):
        db.execute('INSERT INTO research_steps(batch,model,claim,action,result,created,feedback) VALUES(?,?,?,?,?,?,?)',
                   (batch,ROLES[role],key,role+' / '+action,result,time.time(),json.dumps(context)))
        notes.append(key+' '+action+': '+result)

    with session(f.runtime,enabled) as switch:
        def choose(role,key,menu,context):
            model=switch(role)
            f.runtime['message']=role+' choosing next action'
            def ask(prompt):
                return f.suggest('Role: '+role+'. '+prompt,model=model)
            choice=inv.pick(ask,key,menu,context)
            if not enabled():
                raise Paused()
            return choice

        def propose(role):
            menu=options
            if role=='Primary researcher':
                with lock:
                    examples=[json.loads(w) for w, in db.execute(
                        "SELECT witness FROM claims WHERE id LIKE 'bound %' AND witness IS NOT NULL")]
                menu=compatible(options,examples)
                if not menu:
                    return None
            action=choose(role,'a fresh bound consistent with the identity',menu,notes[-5:])
            key=options.pop(action)
            _,op,a,b=key.split()
            with lock,db:
                f.register(db,key,'shape',f'Area {op} {a} x footprint + {b} x gaps',
                           ROLES[role],batch,'Conjectured')
                record(role,key,action,'Proposed '+key,notes[-5:])
            return key

        def test(role,key,exclude=()):
            context=[] if role=='Independent reviewer' else notes[-5:]
            menu={k:v for k,v in inv.TOOLS.items() if k not in exclude}
            tool=choose(role,key,menu,context)
            _,op,a,b=key.split()
            result,witness=inv.experiment(tool,batch,(op,int(a),int(b)))
            with lock,db:
                db.execute('UPDATE claims SET status=?,batch=?,witness=? WHERE id=?',
                           ('Disproven' if witness else 'Experimentally supported',batch,
                            json.dumps(witness) if witness else None,key))
                record(role,key,tool,result,context)
            return tool,witness

        key=pending[0] if pending else propose('Explorer')
        first,witness=test('Explorer',key)
        if not specialists:
            return
        if witness:
            if not options:return
            key=propose('Primary researcher')
            if key is None:return
            first=None
        second,witness=test('Primary researcher',key,[first])
        if witness and options:
            key=propose('Primary researcher')
            if key is None:return
            second,witness=test('Primary researcher',key)
        if witness:return
        # The reviewer sees the claim alone and selects a separate experiment.
        _,witness=test('Independent reviewer',key,[first,second])
        if witness:return
        for _ in range(3):
            with lock:
                stmt,failed=inv.feedback(db,key)
            tactics={k:v for k,v in inv.TACTICS.items() if k not in failed}
            if not tactics:break
            context=notes[-3:]+list(failed.values())
            role='Proof specialist'
            tactic=choose(role,key,tactics,context)
            f.prove(db,lock,key,stmt,[tactics[tactic]],True)
            with lock,db:
                status=db.execute('SELECT status FROM claims WHERE id=?',(key,)).fetchone()[0]
                result=inv.feedback(db,key)[1].get(tactic,status)
                record(role,key,tactic,result,context)
            if status=='Formally proven':break
