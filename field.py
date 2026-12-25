import os
for var in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:os.environ[var]='1'
import sys,time,json,sqlite3,secrets,threading,subprocess,webbrowser,argparse,traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from pathlib import Path
import modules as m
import research
import observatory
import desk
import learning
import workshop
ROOT=m.ROOT
lock=threading.RLock()
workers={}
errors={}
turn=0

def init(folder):
    global db,key,sky
    sky=folder/'sky'/'report.json'
    folder.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(folder/'research.sqlite',check_same_thread=False)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, enabled INTEGER);
    CREATE TABLE IF NOT EXISTS jobs(name TEXT,id INTEGER,lease TEXT,until REAL,n INTEGER,results TEXT, PRIMARY KEY(name,id));
    CREATE INDEX IF NOT EXISTS pending ON jobs(name,n,until);
    CREATE TABLE IF NOT EXISTS leaders(name TEXT PRIMARY KEY,data TEXT);
    CREATE TABLE IF NOT EXISTS samples(seq INTEGER PRIMARY KEY,name TEXT,id INTEGER,rows TEXT,UNIQUE(name,id));
    CREATE INDEX IF NOT EXISTS recent_samples ON samples(name,seq);
    CREATE TABLE IF NOT EXISTS learned(name TEXT PRIMARY KEY,model TEXT);
    UPDATE jobs SET until=0 WHERE n IS NULL;
    """)
    for name in m.MODULES:
        db.execute('INSERT OR IGNORE INTO settings VALUES(?,1)',(name,))
        db.execute('INSERT OR IGNORE INTO leaders VALUES(?,?)',(name,'[]'))
    research.setup(db)
    workshop.setup(db)
    for name in research.CONTROLS:
        rows=leaders(name)
        for item in rows:research.check(name,item)
        db.execute('UPDATE leaders SET data=? WHERE name=?',(json.dumps(rows),name))
    db.commit()
    path=folder/'worker.key'
    if not path.exists():path.write_text(secrets.token_hex(32))
    key=path.read_text().strip()

def leaders(name):
    return json.loads(db.execute('SELECT data FROM leaders WHERE name=?',(name,)).fetchone()[0])

def merge(name,items):
    if name in m.experiments.MODULES:
        keep=[]
        seen=set()
        for x in sorted(items,key=lambda x:(-x['score'],x['seed'],x['index'])):
            design=research.canonical(name,research.genome(name,x))
            if design not in seen:
                seen.add(design)
                keep.append(x)
        if len(keep)>12 and name in research.BOUNDS:
            # Preserve the nine highest scores and three diverse parents.
            lo,hi=map(m.np.array,research.BOUNDS[name])
            bank=m.np.array([research.genome(name,x) for x in keep])/(hi-lo)
            indices=list(range(9))
            while len(indices)<12:
                distance=abs(bank[:,None]-bank[indices]).mean(axis=2).min(axis=1)
                distance[indices]=-1
                indices.append(int(distance.argmax()))
            return [keep[i] for i in sorted(indices)]
        return keep[:12]
    if name=='color':
        best={}
        for x in items:
            if x['score']>best.get(x['bin'],{}).get('score',0):best[x['bin']]=x
        return sorted(best.values(),key=lambda x:-x['score'])
    keep=[]
    for x in sorted(items,key=lambda x:(not x['passed'],-x['score'],x['seed'],x['index'])):
        if all(m.np.linalg.norm(m.np.subtract(x['sig'],y['sig']))>.22 for y in keep):keep.append(x)
        if len(keep)==12:break
    return keep

def claim(w):
    global turn
    workers[w]=(time.time(),'Idle')
    names=list(m.MODULES)
    for _ in names:
        name=names[turn%len(names)]
        turn+=1
        if not db.execute('SELECT enabled FROM settings WHERE name=?',(name,)).fetchone()[0]:continue
        row=db.execute('SELECT id FROM jobs WHERE name=? AND n IS NULL AND until<? ORDER BY id LIMIT 1',(name,time.time())).fetchone()
        model=learning.current(db,name)
        limit=m.MODULES[name][1]
        if row:
            j=row[0]
        elif name in ('color','emergence'):
            used={r[0] for r in db.execute('SELECT id FROM jobs WHERE name=?',(name,))}
            available=set(range(limit))-used
            if not available:continue
            if name=='color':
                j=learning.select_color(available,model,m.palette(33)[0],len(used))
            else:
                j=learning.select_rules(available,model,len(used))
        else:
            j=db.execute('SELECT coalesce(max(id),-1)+1 FROM jobs WHERE name=?',(name,)).fetchone()[0]
            if limit and j>=limit:continue
        ticket=secrets.token_hex(16)
        db.execute('INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,NULL,NULL)',(name,j,ticket,time.time()+120))
        workers[w]=(time.time(),name+' / '+str(j))
        job=dict(name=name,id=j,lease=ticket)
        if research.climbing(name,j):
            job['climb']=research.climb_start(db,name,j,leaders(name))
        elif name in research.BOUNDS:
            job['plan']=research.plan(db,name,j,leaders(name),model)
        if model and name=='shape':
            # Every fourth job tests both rules on the same shapes. The others use whichever is ahead.
            mode='both' if j%4==0 else research.duel(db,name)['use']
            job['policy']={'weights':model['weights'],'mode':mode}
        return job
    return {}

def finish(d):
    name,j=d['name'],d['id']
    args=(name,j,d['lease'])
    if not db.execute('SELECT 1 FROM jobs WHERE name=? AND id=? AND lease=? AND n IS NULL',args).fetchone():return False
    if 'error' in d:
        errors[name]=str(d['error'])[:300]
        db.execute('UPDATE settings SET enabled=0 WHERE name=?',(name,))
        db.execute('UPDATE jobs SET until=0 WHERE name=? AND id=?',args[:2])
        return False
    n,items=d['result']
    expected={'shape':48,'color':min(64,33**3-j*64)*33**3}.get(name,m.experiments.BATCH)
    climbing=research.climbing(name,j)
    if climbing:expected=m.experiments.TRIES
    if n!=expected:raise ValueError('bad range')
    previous=leaders(name)
    if name in research.BOUNDS:
        if any('parents' not in item for item in items):raise ValueError('update worker')
        research.credit(db,name,j,n,items)
        if not climbing:research.record(db,name,j,bool(items and (not previous or items[0]['score']>previous[0]['score'])))
    if name=='shape':
        workshop.remember(db,items)
        tally=d.get('tally')
        if tally:db.execute('INSERT OR REPLACE INTO duels VALUES(?,?,?,?)',(name,j,int(tally['learned']),int(tally['plain'])))
    if name in research.CONTROLS:
        for item in items:research.check(name,item)
    data=json.dumps(merge(name,previous+items),allow_nan=False)
    learning.record(db,name,j,d.get("samples",[]))
    db.execute('UPDATE jobs SET n=?,results=? WHERE name=? AND id=?',(n,json.dumps(items,allow_nan=False),name,j))
    db.execute('UPDATE leaders SET data=? WHERE name=?',(data,name))
    return True

def status():
    out={'workers':[(w,s) for w,(t,s) in workers.items() if time.time()-t<12],'errors':errors}
    for name,on in db.execute('SELECT * FROM settings'):
        n,count=db.execute('SELECT coalesce(sum(n),0),count(n) FROM jobs WHERE name=?',(name,)).fetchone()
        limit=m.MODULES[name][1]
        out[name]=dict(on=on,n=n,jobs=count,top=leaders(name),limit=limit,done=count==limit)
        if name in research.CONTROLS:out[name]['reference']=research.reference(name)
        if name in research.BOUNDS:out[name].update(memory=research.stats(db,name),methods=research.methods(db,name))
        if name=='shape':out[name]['duel']=research.duel(db,name)
        model=learning.current(db,name)
        if model:model.pop('weights')
        trained=db.execute('SELECT count(*) FROM samples WHERE name=?',(name,)).fetchone()[0]
        out[name].update(learning=model,observed=trained,warmup=learning.WARMUP)
    return out

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,b,kind='application/json'):
        if kind=='application/json':b=json.dumps(b).encode()
        self.send_response(200)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.end_headers()
        self.wfile.write(b)
    def valid(self):
        return self.headers.get('Host') in ['127.0.0.1:'+str(port),'localhost:'+str(port)]
    def do_GET(self):
        if not self.valid():return self.send_error(403)
        if self.path=='/':
            return self.send((ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        if self.path=='/research.json':return self.send(reports.state())
        if self.path=='/desk.js':
            return self.send((ROOT/'desk.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path in ('/report.html','/package.zip'):
            file=reports.root/self.path[1:]
            if not file.exists():return self.send_error(404)
            return self.send(file.read_bytes(),'application/zip' if file.suffix=='.zip' else 'text/html; charset=utf-8')
        if self.path=='/roman.json':
            return self.send(json.loads(sky.read_text()) if sky.exists() else None)
        if self.path=='/workshop.js':
            return self.send((ROOT/'workshop.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path in tools.GET:
            body,kind=tools.get(self.path)
            if body is None:return self.send_error(404)
            return self.send(body,kind or 'application/json')
        if self.path.startswith('/shape/'):
            try:
                _,_,seed,index,kind=self.path.split('/')
                body,mime=tools.shape_file(int(seed),int(index),kind.removesuffix('.stl'))
            except ValueError:return self.send_error(404)
            return self.send(body,mime or 'application/json')
        if self.path=='/citizen.json':
            return self.send(science.state())
        if self.path=='/citizen.js':
            return self.send((ROOT/'citizen.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path.startswith('/sky/'):
            for path in sky.parent.glob('r01059_*_preview.png'):
                if self.path=='/sky/'+path.name:return self.send(path.read_bytes(),'image/png')
            return self.send_error(404)
        if self.path in ['/state','/archive.json']:
            with lock:
                out=status()
                if self.path=='/archive.json':
                    out['citizen']=science.reports()
                    out['skyModels']=science.models()
                    out['stars']=science.stars()
                    out['reviews']=tools.reviews()
                    out['measurements']=tools.measurements()
                    if sky.exists():out['roman']=json.loads(sky.read_text())
                    out['observations']=[(a,b,json.loads(c)) for a,b,c in db.execute('SELECT name,id,rows FROM samples ORDER BY seq')]
                    out['features']=learning.FEATURES
                    out['models']={name:learning.current(db,name) for name in m.MODULES}
                    out['batches']=[(a,b,c,json.loads(d)) for a,b,c,d in db.execute('SELECT name,id,n,results FROM jobs WHERE n IS NOT NULL')]
            return self.send(out)
        if self.path.startswith('/mesh/'):
            try:
                _,_,s,file=self.path.split('/')
                i,ext=file.split('.')
                seed,index=int(s),int(i)
                if not (20700000000000<=seed<20701000000000 and 0<=index<48):raise ValueError()
                if ext=='png':return self.send(m.preview(seed,index),'image/png')
                if ext=='stl':return self.send(m.model(seed,index).export(file_type='stl'),'application/octet-stream')
            except Exception:pass
        self.send_error(404)
    def do_POST(self):
        if not self.valid() or self.headers.get('Content-Type')!='application/json':return self.send_error(403)
        origin=self.headers.get('Origin')
        if origin and origin!='http://'+self.headers['Host']:return self.send_error(403)
        if self.path not in ('/toggle','/citizen-toggle','/research-run','/goal.stl',*tools.POST) and not secrets.compare_digest(self.headers.get('X-Worker',''),key):return self.send_error(403)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<100000:raise ValueError()
            d=json.loads(self.rfile.read(size))
            if self.path in tools.POST or self.path=='/goal.stl':
                # Slow work stays outside the queue lock. The message is written for the person using the page.
                try:
                    if self.path=='/goal.stl':return self.send(tools.goal_file(d),'model/stl')
                    return self.send(dict(ok=True,result=tools.post(self.path,d)))
                except (ValueError,KeyError,TypeError,StopIteration) as e:return self.send(dict(ok=False,error=str(e) or 'Check the values'))
            with lock,db:
                if self.path=='/claim':out=claim(d['worker'])
                elif self.path=='/finish':out=finish(d)
                elif self.path=='/citizen-toggle':out=science.toggle()
                elif self.path=='/research-run':out=reports.run()
                elif self.path=='/toggle':
                    name=d['name']
                    db.execute('UPDATE settings SET enabled=1-enabled WHERE name=?',(name,))
                    errors.pop(name,None)
                    out=True
                else:raise ValueError()
            self.send(out)
        except Exception:traceback.print_exc();self.send_error(400)

def compute(job):
    samples=job['samples']=[]
    if 'climb' in job:return research.climb(job['name'],job['id'],job['climb'])
    if 'plan' in job:return research.run(job['name'],job['id'],job['plan'],samples)
    run=m.MODULES[job['name']][0]
    if job['name']=='emergence':return run(job['id'],samples=samples)
    policy=job.pop('policy',None)
    if job['name']=='shape':
        job['tally']={}
        return run(job['id'],samples=samples,policy=policy,tally=job['tally'])
    return run(job['id'],samples=samples,policy=policy)

def work(token,label):
    urlopen=build_opener(ProxyHandler({})).open
    def post(path,d):
        req=Request(url+path,json.dumps(d).encode(),{'Content-Type':'application/json','X-Worker':token})
        with urlopen(req,timeout=15) as r:return json.load(r)
    while True:
        job=post('/claim',dict(worker=label))
        if not job:time.sleep(2);continue
        try:
            job['result']=compute(job)
            job.pop('plan',None)
        except Exception as e:traceback.print_exc();job['error']=str(e)
        post('/finish',job)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--worker')
    ap.add_argument('--port',type=int,default=8731)
    ap.add_argument('--workers',type=int,default=2)
    ap.add_argument('--no-browser',action='store_true')
    ap.add_argument('--data',type=Path,default=ROOT/'data')
    args=ap.parse_args()
    port=args.port
    url='http://127.0.0.1:'+str(port)
    if args.worker:
        work(os.environ.get('FIELD_TOKEN') or __import__('getpass').getpass('Coordinator key: '),args.worker)
        sys.exit()
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    init(args.data)
    science=observatory.Observatory(sky.parent)
    reports=desk.Desk(args.data)
    tools=workshop.Workshop(db,lock,args.data)
    print('Field Lab',url,flush=True)
    children=[]
    try:
        for i in range(args.workers):
            children.append(subprocess.Popen([sys.executable,str(ROOT/'field.py'),'--worker','Local '+str(i+1),'--port',str(port)],env=dict(os.environ,FIELD_TOKEN=key)))
        if not args.no_browser:webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        for p in children:p.terminate()
        server.server_close()
