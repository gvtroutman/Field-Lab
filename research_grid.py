"""Research station coordinator and offline result replay."""
import argparse
from contextlib import closing
from hashlib import sha256
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import io
import json
import math
from pathlib import Path
import random
import secrets
import sqlite3
import threading
import time
from zipfile import ZipFile,ZIP_DEFLATED

import cross_lab as lab
import station_node as node
import campaign_audit as audit
import counterexample_study as revisions
import experiment_design as design
import confirmation

ROOT=Path(__file__).resolve().parent
LEASE=120
METHODS=('primary','independent')


def check(ok,message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return sha256(raw).hexdigest()


def nominations(folder):
    path=folder/'reviews.sqlite'
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        return [m for raw, in db.execute('SELECT meta FROM rounds ORDER BY rowid DESC')
                if (m:=json.loads(raw)).get('nomination')]


def prepare(folder,rid,*,demonstration=False):
    meta=next((r for r in nominations(folder) if r['round']==rid),None)
    check(meta,'Select a pinned director nomination.')
    with closing(sqlite3.connect((folder/'reviews.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        raw=db.execute('SELECT evidence FROM rounds WHERE id=?',(rid,)).fetchone()[0]
    check(sha(raw)==meta['package'],'Pinned archive changed.')
    with ZipFile(io.BytesIO(raw)) as z:
        director=json.loads(z.read('director.json'))
        original=json.loads(z.read('cross_lab.json'))['plan']
    check(director['snapshot']==meta['snapshot'] and original['protocol']['code']==lab.protocol()['code'],
          'The station software must match the nominated snapshot.')
    job_id,source=meta['finding'].split('/')
    job=next(j for j in director['jobs'] if j['id']==job_id)
    plan=job['plan']
    target=plan['target']
    check(source in job['activeSources'] and job['result']['comparisons'][source]['action']=='Nominate for independent confirmation',
          'The selected rule has no nomination.')
    seen={lab.identity(target,v) for pool in [original['sources'][target]['train'],original['targets'][target],plan['pairs']]
          for pair in pool for v in pair}
    # One reproducible challenge per original rule and design set, even on repeated reviews.
    if demonstration:
        live=prepare(folder,rid)
        seen.update(lab.identity(target,v) for pair in live['fresh'] for v in pair)
    seed=int(lab.digest([job_id,source,'station-demo' if demonstration else 'station-1'])[:16],16)
    rng=random.Random(seed)
    designs=[]
    for _ in range(30000):
        v=lab.draw(target,rng)
        identity=lab.identity(target,v)
        if identity not in seen:
            seen.add(identity)
            designs.append(v)
        if len(designs)==192:
            break
    check(len(designs)==192 and len(plan['pairs'])==96,'Insufficient distinct design pairs.')
    fresh=[designs[i:i+2] for i in range(0,192,2)]
    rule=plan['rules'][source]
    check(lab.choices(target,plan['pairs'],rule)==plan['picks'][source],'Changed source rule.')
    return dict(demonstration=demonstration,version=node.version(),snapshot=meta['snapshot'],package=meta['package'],finding=meta['finding'],
                source=source,target=target,rule=rule,setting=plan['setting'],seed=seed,
                replay=plan['pairs'],expected=job['result']['scores'],fresh=fresh,
                picks=lab.choices(target,fresh,rule),excluded=sorted(lab.digest(x) for x in seen-
                {lab.identity(target,v) for v in designs}))


def task(plan,batch,method):
    start=batch*node.SIZE
    return dict(target=plan['target'],method=method,setting=plan['setting'],version=plan['version'],
                pairs=(plan['replay']+plan['fresh'])[start:start+node.SIZE])


def valid(scores):
    return isinstance(scores,list) and len(scores)==node.SIZE and all(
        isinstance(pair,list) and len(pair)==2 and all(type(v) in (float,int) and math.isfinite(v)
        and abs(v)<1e6 for v in pair) for pair in scores)


def agree(a,b):
    return all(abs(x-y)<=lab.EPS for left,right in zip(a,b,strict=True) for x,y in zip(left,right,strict=True))


def assess(plan,returns):
    pairs={}
    for r in returns:
        check(valid(r['scores']) and r['method'] in METHODS and 0<=r['batch']<24,'Invalid score record.')
        pool=pairs.setdefault(r['batch'],{})
        check(r['method'] not in pool and all(x['station']!=r['station'] for x in pool.values()),'Duplicate station or return.')
        pool[r['method']]=r
    disputed=[]
    confirmed=[]
    for i,group in sorted(pairs.items()):
        if len(group)<2:
            continue
        a,b=(group[k]['scores'] for k in METHODS)
        if not agree(a,b) or (i<12 and not all(agree(s,plan['expected'][i*node.SIZE:(i+1)*node.SIZE]) for s in (a,b))):
            disputed.append(i)
        else:
            confirmed.append(i)
    result=dict(confirmed=confirmed,disputed=disputed,state='Disputed' if disputed else 'Collecting')
    if len(confirmed)==24:
        scores=[row for i in range(12,24) for row in pairs[i]['primary']['scores']]
        result.update(state='Complete',challenge=lab.metrics(plan['picks'],scores))
    return result


def database(folder):
    db=sqlite3.connect(folder/'grid.sqlite',timeout=15)
    db.row_factory=sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS audits(run TEXT PRIMARY KEY,commitment TEXT,fingerprint TEXT,report TEXT,checksum TEXT);
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, finding TEXT UNIQUE, plan TEXT, locked REAL, paused INTEGER);
    CREATE TABLE IF NOT EXISTS stations(id TEXT PRIMARY KEY, run TEXT, label TEXT, secret TEXT UNIQUE,
         revoked INTEGER DEFAULT 0, last REAL, UNIQUE(run,label COLLATE NOCASE));
    CREATE TABLE IF NOT EXISTS tasks(run TEXT,batch INTEGER,method TEXT,station TEXT,lease TEXT,
         expiry REAL DEFAULT 0, received REAL,scores TEXT,PRIMARY KEY(run,batch,method));
    """)
    return db


def record(db,rid):
    row=db.execute('SELECT * FROM runs WHERE id=?',(rid,)).fetchone()
    check(row,'Unknown campaign.')
    plan=json.loads(row['plan'])
    check(lab.digest(plan)==rid,'Campaign commitment mismatch.')
    return row,plan


def results(db,rid):
    return [dict(batch=i,method=m,station=s,received=t,scores=json.loads(raw)) for i,m,s,t,raw in
            db.execute('SELECT batch,method,station,received,scores FROM tasks WHERE run=? AND scores IS NOT NULL ORDER BY batch,method',(rid,))]


def work(folder,secret,body):
    check(isinstance(body,dict) and isinstance(secret,str) and secret,'Invalid station request.')
    with closing(database(folder)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        station=db.execute('SELECT * FROM stations WHERE secret=? AND revoked=0',(sha(secret.encode()),)).fetchone()
        check(station,'Unknown or revoked station.')
        sid,rid=station['id'],station['run']
        row,plan=record(db,rid)
        check(body.get('version')==plan['version'],'Use the matching station kit.')
        stamp=time.time()
        db.execute('UPDATE stations SET last=? WHERE id=?',(stamp,sid))
        if body.get('op')=='submit':
            check(body.get('run')==rid and type(body.get('batch')) is int and body.get('method') in METHODS
                  and isinstance(body.get('lease'),str) and valid(body.get('scores')),'Malformed result.')
            values=(rid,body['batch'],body['method'],sid,body['lease'])
            where=' WHERE run=? AND batch=? AND method=? AND station=? AND lease=?'
            t=db.execute('SELECT * FROM tasks'+where,values).fetchone()
            check(t,'Wrong station or superseded lease.')
            raw=lab.encode(body['scores'])
            if t['scores']:
                check(raw==t['scores'],'A different answer was already recorded.')
                return dict(accepted=True)
            check(t['expiry']>stamp,'Lease expired. Request another task.')
            db.execute('UPDATE tasks SET scores=?,received=?'+where,(raw,stamp,*values))
            return dict(accepted=True)
        check(body.get('op')=='claim','Unsupported operation.')
        if row['paused']:
            return dict(state='Paused')
        state=assess(plan,results(db,rid))['state']
        if state!='Collecting':
            return dict(state=state)
        t=db.execute('SELECT * FROM tasks WHERE run=? AND station=? AND scores IS NULL AND expiry>?',
                     (rid,sid,stamp)).fetchone()
        if not t:
            t=db.execute("""SELECT * FROM tasks t WHERE run=? AND scores IS NULL AND expiry<=?
                  AND NOT EXISTS(SELECT 1 FROM tasks other WHERE other.run=t.run AND other.batch=t.batch
                    AND other.method!=t.method AND other.station=? AND (other.scores IS NOT NULL OR other.expiry>?))
                  ORDER BY batch,method DESC LIMIT 1""",(rid,stamp,sid,stamp)).fetchone()
            if not t:
                return dict(state='Waiting for another station')
            lease=secrets.token_hex(16)
            db.execute('UPDATE tasks SET station=?,lease=?,expiry=? WHERE run=? AND batch=? AND method=?',
                       (sid,lease,stamp+LEASE,rid,t['batch'],t['method']))
        else:
            lease=t['lease']
        return dict(job=dict(task(plan,t['batch'],t['method']),batch=t['batch'],run=rid,lease=lease))


def bundle(files):
    buf=io.BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        for name,raw in files.items():
            z.writestr(name,raw)
    return buf.getvalue()


def kit():
    return {**{n:(ROOT/n).read_bytes() for n in node.FILES},
            'requirements.txt':b'numpy==2.3.5\nscipy==1.17.0\n',
            'README.md':(ROOT/'STATIONS.md').read_bytes()}


def evidence_bundle(data):
    files=kit()
    for module in (design,revisions,audit,confirmation):
        path=Path(module.__file__)
        files[path.name]=path.read_bytes()
    files['research_grid.py']=Path(__file__).read_bytes()
    files['campaign.json']=lab.encode(data)
    if data.get('confirmation'):
        files['CONFIRMATION.md']=confirmation.summary(data)
    return bundle(files)


def admin(folder,body):
    check(isinstance(body,dict),'Expected an object.')
    op=body.get('op')
    if op in ('knowledge','sync','archive'):
        import knowledge_base
        return knowledge_base.query(folder,body)
    if op=='kit':
        return bundle(kit())
    with closing(database(folder)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        if op=='list':
            runs=[r[0] for r in db.execute('SELECT id FROM runs ORDER BY rowid DESC')]
            return dict(runs=runs,nominations=[dict(id=m['round'],title=m['title'],snapshot=m['snapshot']) for m in nominations(folder)])
        if op=='create':
            plan=prepare(folder,body.get('round'))
            rid=lab.digest(plan)
            check(not db.execute('SELECT 1 FROM runs WHERE finding=?',(plan['finding'],)).fetchone(),
                  'This finding already has a campaign.')
            db.execute('INSERT INTO runs VALUES(?,?,?,?,0)',(rid,plan['finding'],lab.encode(plan),time.time()))
            db.executemany('INSERT INTO tasks(run,batch,method) VALUES(?,?,?)',
                           [(rid,i,k) for i in range(24) for k in METHODS])
            audit.register(db,rid,plan,time.time())
            return dict(id=rid)
        rid=body.get('id')
        check(isinstance(rid,str),'Choose a campaign.')
        row,plan=record(db,rid)
        audit.register(db,rid,plan,time.time())
        if op=='pause':
            check(type(body.get('paused')) is bool,'Choose pause or resume.')
            db.execute('UPDATE runs SET paused=? WHERE id=?',(body['paused'],rid))
            return dict(ok=True)
        if op=='enroll':
            name=body.get('label')
            check(isinstance(name,str) and 0<len(name.strip())<=60 and name.isprintable(),'Enter a station name.')
            key=secrets.token_urlsafe(32)
            sid=secrets.token_hex(10)
            try:
                db.execute('INSERT INTO stations(id,run,label,secret) VALUES(?,?,?,?)',(sid,rid,name.strip(),sha(key.encode())))
            except sqlite3.IntegrityError:
                raise ValueError('Choose a distinct station name.') from None
            return dict(station=sid,key=key)
        if op=='revoke':
            sid=body.get('station')
            check(isinstance(sid,str) and db.execute('UPDATE stations SET revoked=1 WHERE id=? AND run=?',(sid,rid)).rowcount,'Unknown station.')
            db.execute('UPDATE tasks SET lease=NULL,station=NULL,expiry=0 WHERE run=? AND station=? AND scores IS NULL',(rid,sid))
            return dict(ok=True)
        stations=[dict(r) for r in db.execute('SELECT id,label,last,revoked FROM stations WHERE run=?',(rid,))]
        returned=results(db,rid)
        result=assess(plan,returned)
        if op in ('audit','revision','confirm','export','raw'):
            data=dict(id=rid,plan=plan,locked=row['locked'],returns=returned,result=result)
            if op!='raw':
                data['audit']=audit.report(db,data,replay)
            if op=='audit':
                return data['audit']
            if op in ('revision','confirm','export'):
                data['revision']=revisions.study(db,data,replay)
                data['design']=design.recommend(data)
                if op=='revision' and (not data['revision'] or data['design']['status']=='Proposed'):
                    return dict(study=data['revision'],design=data['design'])
                outcome=confirmation.run(db,data,replay)
                if outcome:
                    data['confirmation']=outcome
                if data['revision']:
                    import knowledge_base
                    db.commit()
                    knowledge_base.remember(folder,data,replay,evidence_bundle)
                if op=='revision':
                    return dict(study=data['revision'],design=data['design'])
                if op=='confirm':
                    return dict(confirmation=outcome)
            return evidence_bundle(data)
        check(op=='view','Unknown operation.')
        for s in stations:
            s['completed']=sum(r['station']==s['id'] for r in returned)
        return dict(id=rid,source=plan['source'],target=plan['target'],snapshot=plan['snapshot'],locked=row['locked'],
                    paused=bool(row['paused']),stations=stations,result=result,received=len(returned),
                    active=db.execute('SELECT count(*) FROM tasks WHERE run=? AND expiry>? AND scores IS NULL',(rid,time.time())).fetchone()[0])


def replay(data):
    plan=data['plan']
    check(data['id']==lab.digest(plan) and plan['version']==node.version(),'Wrong commitment or station software.')
    check(len(plan['fresh'])==len(plan['replay'])==96 and len(plan['expected'])==96,'Incorrect campaign size.')
    check(lab.choices(plan['target'],plan['fresh'],plan['rule'])==plan['picks'],'Changed choices.')
    seen=set(plan['excluded'])
    check(all(lab.digest(lab.identity(plan['target'],v)) in seen for pair in plan['replay'] for v in pair),
          'Missing replay exclusion.')
    rng=random.Random(plan['seed'])
    generated=[]
    for _ in range(30000):
        v=lab.draw(plan['target'],rng)
        identity=lab.digest(lab.identity(plan['target'],v))
        if identity not in seen:
            seen.add(identity)
            generated.append(v)
        if len(generated)==192:
            break
    check(generated==sum(plan['fresh'],[]),'Changed challenge designs.')
    result=assess(plan,data['returns'])
    check(result==data['result'],'Changed campaign outcome.')
    failures=[]
    for r in data['returns']:
        check(r['received']>=data['locked'],'Return predates commitment.')
        computed=node.compute(task(plan,r['batch'],r['method']))
        if not agree(computed,r['scores']):
            failures.append((r['batch'],r['method']))
    check(not failures,'Station results disagree with local replay. '+str(failures))
    if 'audit' in data:
        info=data['audit']
        check(lab.digest(info['lock'])==info['fingerprint'],'Changed sensitivity fingerprint.')
        audit.verify(info['lock'],data)
        expected=audit.evaluate(data) if result['state']=='Complete' else None
        check(expected==info['analysis'],'Changed sensitivity analysis.')
    if 'revision' in data:
        revisions.verify(data)
    if 'design' in data:
        check('revision' in data and data['design']==design.recommend(data),'Changed experimental design.')
    if 'confirmation' in data:
        confirmation.verify(data)
    return result['state']


def endpoint(folder,port,private):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(20)

        def reply(self,data,mime='application/json'):
            if not isinstance(data,bytes):
                data=lab.encode(data).encode()
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Referrer-Policy','no-referrer')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if private and self.path.partition('?')[0]=='/knowledge' and self.headers.get('Host')==self.server.host:
                return self.reply((ROOT/'knowledge.html').read_bytes(),'text/html; charset=utf-8')
            if private and self.path=='/' and self.headers.get('Host')==self.server.host:
                return self.reply((ROOT/'research_grid.html').read_bytes(),'text/html; charset=utf-8')
            self.send_error(404)

        def do_POST(self):
            allowed=('/admin' if private else '/work')
            origin=self.headers.get('Origin')
            if (self.path!=allowed or self.headers.get('Host')!=self.server.host or
                origin!=('http://'+self.server.host if private else None) or
                self.headers.get('Content-Type')!='application/json'):
                return self.send_error(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                check(0<size<=16384,'Bad request size.')
                body=json.loads(self.rfile.read(size))
                if private:
                    data=admin(folder,body)
                else:
                    auth=self.headers.get('Authorization','')
                    check(auth.startswith('Bearer '),'Missing station credential.')
                    data=work(folder,auth[7:],body)
                self.reply(data,'application/zip' if isinstance(data,bytes) else 'application/json')
            except (ValueError,RecursionError) as e:
                self.reply(dict(error=str(e)[:200]))
            except (sqlite3.Error,TypeError,KeyError,OSError,ArithmeticError):
                self.reply(dict(error='Invalid data or unavailable station ledger.'))
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.host='127.0.0.1:'+str(server.server_port)
    return server


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=ROOT/'data')
    parser.add_argument('--port',type=int,default=8750)
    parser.add_argument('--worker-port',type=int,default=8751)
    parser.add_argument('--replay',type=Path)
    parser.add_argument('--confirm',type=Path,help='Recheck an exported station ZIP and execute its frozen plan')
    parser.add_argument('--plan',type=Path,help='Separately saved Phase 22 JSON')
    parser.add_argument('--output',type=Path,help='New confirmation evidence ZIP')
    args=parser.parse_args()
    if args.confirm:
        if not args.plan or not args.output or args.replay:
            parser.error('--confirm requires --plan and --output and excludes --replay')
        with ZipFile(args.confirm) as z:
            data=json.loads(z.read('campaign.json'))
        check('confirmation' not in data and data.get('design')==json.loads(args.plan.read_bytes()),
              'Expected an unconfirmed campaign and its matching saved plan.')
        check(data['plan']['version']==node.version() and lab.digest(data['plan'])==data['id'],
              'Campaign commitment or software changed.')
        with closing(sqlite3.connect(':memory:')) as db:
            result=confirmation.run(db,data,replay)
            check(result,'No complete proposal to execute.')
            data['confirmation']=result
        with args.output.open('xb') as out:
            out.write(evidence_bundle(data))
        print(confirmation.summary(data))
        raise SystemExit
    if args.replay:
        archive=json.loads(args.replay.read_bytes())
        if archive['plan']['demonstration']:
            print('Local software demonstration only.')
        print('Verified submitted batches. Campaign state:',replay(archive))
        if archive.get('confirmation'):
            print(confirmation.summary(archive))
        if archive.get('revision'):
            print('Revision study',archive['revision']['outcome']['verdict'])
        if archive.get('design'):
            print('Follow-up design',archive['design']['status'],archive['design'].get('fingerprint',''))
        if archive.get('audit'):
            info=archive['audit']
            print('Sensitivity commitment',info['fingerprint'])
            print('Prospective' if info['lock']['prospective'] else 'Retrospective',
                  info['analysis']['verdict'] if info['analysis'] else 'Analysis withheld')
        else:
            print('No sensitivity audit included.')
    else:
        args.data.mkdir(parents=True,exist_ok=True)
        with endpoint(args.data,args.port,True) as private,endpoint(args.data,args.worker_port,False) as relay:
            threading.Thread(target=relay.serve_forever,daemon=True).start()
            print('Research stations at http://'+private.host,flush=True)
            try:
                private.serve_forever()
            finally:
                relay.shutdown()
