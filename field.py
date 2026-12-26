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
import networks
import learning
import workshop
import frontier
import sensitivity
import questions
import question_campaign
import question_director
import replication
import thermal_pilot
import physical_study
import freeform
import missions
import voxel_lab
import open_math
import formal
import historical
import qwxrk
import study_book
projects=qwxrk.builtins()
project_slot=threading.BoundedSemaphore(1)
ROOT=m.ROOT
lock=threading.RLock()
question_slot=threading.BoundedSemaphore(1)
workers={}
errors={}
turn=0

def init(folder, campaigns=False):
    global db,key,sky,registry
    Handler.campaign_index=folder/'reports'/'summary.json'
    sky=folder/'sky'/'report.json'
    folder.mkdir(exist_ok=True,parents=True)
    registry=replication.Registry(folder)
    projects.journal=qwxrk.evidence_log.Journal(folder)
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
    for name in [*m.MODULES, 'conjecture', *open_math.NAMES]:
        db.execute('INSERT OR IGNORE INTO settings VALUES(?,1)',(name,))
        db.execute('INSERT OR IGNORE INTO leaders VALUES(?,?)',(name,'[]'))
    formal.setup(db)
    missions.setup(db,campaigns)
    research.setup(db)
    workshop.setup(db)
    # Retain every original job and pass. Keep incompatible scores out of v2.
    db.execute("CREATE TABLE IF NOT EXISTS shape_versions(version INTEGER PRIMARY KEY, previous_jobs INTEGER)")
    if not db.execute("SELECT 1 FROM shape_versions WHERE version=2").fetchone():
        for table in ('samples','learned','leaders','duels'):
            db.execute(f"UPDATE {table} SET name='shape-v1' WHERE name='shape'")
        db.execute("INSERT INTO leaders VALUES('shape','[]')")
        db.execute("INSERT INTO shape_versions SELECT 2,count(n) FROM jobs WHERE name='shape'")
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
    names=[*m.MODULES, 'conjecture', *open_math.NAMES]
    campaigns={r[0] for r in db.execute("SELECT name FROM campaign")}
    for _ in names:
        name=names[turn%len(names)]
        turn+=1
        if not db.execute('SELECT enabled FROM settings WHERE name=?',(name,)).fetchone()[0]:continue
        if name in campaigns:
            limit=m.MODULES[name][1]
            ready=(name=='shape' and ((turn-1)//len(names))%2==0) or (
                limit and db.execute('SELECT count(n) FROM jobs WHERE name=?',(name,)).fetchone()[0]>=limit)
            if ready:
                mission=missions.claim(db,name)
                if mission:
                    workers[w]=(time.time(),name+' target / '+str(mission['id']))
                    return mission
                if name!='shape':continue
        row=db.execute('SELECT id FROM jobs WHERE name=? AND n IS NULL AND until<? ORDER BY id LIMIT 1',(name,time.time())).fetchone()
        if name=='conjecture' and not row and db.execute(
                "SELECT 1 FROM jobs WHERE name='conjecture' AND n IS NULL").fetchone():
            continue
        model=learning.current(db,name)
        limit=None if name in ('conjecture', *open_math.NAMES) else m.MODULES[name][1]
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
        if name in open_math.NAMES:
            previous=leaders(name)
            if previous and (name=='cavities' or (name=='no3' and j%6) or (name=='heilbronn' and j%5==1)):
                job['parent']=previous[0]['coords']
                job['source']=previous[0]['batch']
            return job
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
    if d.get("mission"):return missions.finish(db,d,errors)
    name,j=d['name'],d['id']
    args=(name,j,d['lease'])
    if not db.execute('SELECT 1 FROM jobs WHERE name=? AND id=? AND lease=? AND n IS NULL',args).fetchone():return False
    if 'error' in d:
        errors[name]=str(d['error'])[:300]
        db.execute('UPDATE settings SET enabled=0 WHERE name=?',(name,))
        db.execute('UPDATE jobs SET until=0 WHERE name=? AND id=?',args[:2])
        return False
    n,items=d['result']
    if name in open_math.NAMES:
        if type(n) is not int or not 1<=n<=5001 or items['batch']!=j:
            raise ValueError('Bad math batch')
        checked=open_math.check(name,items['coords'])
        if checked['score']!=items['score']:
            raise ValueError('Math score mismatch')
        result=dict(batch=j,source=d.get('source'),coords=items['coords'],**checked)
        if name=='cavities':result['method']='wall-sharing and bridge pruning'
        data=json.dumps(result,allow_nan=False)
        db.execute('UPDATE jobs SET n=?,results=? WHERE name=? AND id=?',(n,data,name,j))
        previous=leaders(name)
        if not previous or result['score']>previous[0]['score']:
            ranking=[result]+previous if name=='cavities' else [result]
            db.execute('UPDATE leaders SET data=? WHERE name=?',(json.dumps(ranking),name))
        return True
    if name=='conjecture':
        if n != (27622 if j==0 else voxel_lab.BATCH) or items['total']!=n or items.get('batch',0)!=j:
            raise ValueError('Bad voxel batch')
        voxel_lab.record(db,j,items,leaders(name))
        db.execute('UPDATE jobs SET n=?,results=? WHERE name=? AND id=?',
                   (n,json.dumps(items,allow_nan=False),name,j))
        return True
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
        if any(r.get('version')!=2 or r['seed']!=m.geo.V2_SEED+j for r in items):
            raise ValueError('Shape worker needs an upgrade')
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
    out={'canSimulate':True,'canBuild':True,'canResearch':True,'canDirect':True,'workers':[(w,s) for w,(t,s) in workers.items() if time.time()-t<12],'errors':errors}
    for name,on in db.execute('SELECT * FROM settings'):
        n,count=db.execute('SELECT coalesce(sum(n),0),count(n) FROM jobs WHERE name=?',(name,)).fetchone()
        if name in open_math.NAMES:
            active=db.execute('SELECT 1 FROM jobs WHERE name=? AND n IS NULL AND until>?',(name,time.time())).fetchone()
            out[name]=dict(on=on,n=n,jobs=count,top=leaders(name),active=bool(active))
            continue
        if name=='conjecture':
            active=db.execute("SELECT 1 FROM jobs WHERE name=? AND n IS NULL AND until>?",(name,time.time())).fetchone()
            out[name]=dict(on=on,n=n,jobs=count,top=[],rules=leaders(name),active=bool(active),done=False)
            continue
        limit=m.MODULES[name][1]
        out[name]=dict(on=on,n=n,jobs=count,top=leaders(name),limit=limit,done=count==limit)
        if name in research.CONTROLS:out[name]['reference']=research.reference(name)
        if name in research.BOUNDS:out[name].update(memory=research.stats(db,name),methods=research.methods(db,name))
        if name=='shape':
            previous=db.execute('SELECT previous_jobs FROM shape_versions WHERE version=2').fetchone()[0]
            out[name].update(duel=research.duel(db,name),version=2,currentN=48*(count-previous))
        model=learning.current(db,name)
        if model:model.pop('weights')
        trained=db.execute('SELECT count(*) FROM samples WHERE name=?',(name,)).fetchone()[0]
        out[name].update(learning=model,observed=trained,warmup=learning.WARMUP)
    out['formal']=formal.state(db)
    statuses={r['key']:r['status'] for r in out['formal']['claims']}
    for r in out['conjecture']['rules']:
        r['status']='Disproven' if 'refuted' in r else statuses.get(formal.geometry_key(r["rule"]),'Experimentally supported')
    for name,progress in missions.state(db).items():
        out[name]['mission']=progress
    return out

class Handler(BaseHTTPRequestHandler):
    campaign_index=ROOT/'data'/'reports'/'summary.json'
    def log_message(self,*args):pass
    def send(self,b,kind='application/json'):
        if kind=='application/json':b=json.dumps(b).encode()
        self.send_response(200)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        try:
            self.end_headers()
            self.wfile.write(b)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # A closed tab cannot receive another response. Never retry a recorded run.
            self.close_connection=True
    def valid(self):
        return self.headers.get('Host') in ['127.0.0.1:'+str(port),'localhost:'+str(port)]
    def do_GET(self):
        if not self.valid():return self.send_error(403)
        if self.path=='/':
            return self.send((ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        if self.path=='/physical':
            return self.send((ROOT/'physical.html').read_bytes(),'text/html; charset=utf-8')
        if self.path.startswith('/thermal'):
            asset=thermal_pilot.asset(self.path)
            if asset:return self.send(*asset)
        if self.path=='/trials.html':
            return self.send(replication.page(),'text/html; charset=utf-8')
        if self.path=='/replication':
            return self.send(replication.page(host=True),'text/html; charset=utf-8')
        if self.path=='/proofs.json':
            with lock:
                data=formal.archive(db)
            return self.send(data)
        if self.path.startswith('/proof/') and self.path.endswith('.lean'):
            try:
                number=int(self.path[7:-5])
                with lock:
                    row=db.execute('SELECT source FROM proof_attempts WHERE id=? AND accepted=1',(number,)).fetchone()
                if row:return self.send(row[0].encode(),'text/plain; charset=utf-8')
            except (ValueError,OverflowError):pass
            return self.send_error(404)
        if self.path.startswith('/conjecture/'):
            try:
                batch=int(self.path.split('/')[-1].removesuffix('.json'))
                with lock:
                    row=db.execute("SELECT results FROM jobs WHERE name='conjecture' AND id=? AND n IS NOT NULL",(batch,)).fetchone()
                if row and row[0]!='[]':return self.send(json.loads(row[0]))
            except (ValueError,OverflowError):pass
            return self.send_error(404)
        if self.path=='/research.json':return self.send(reports.state())
        if self.path in ('/history','/history.json'):
            return self.send(history.state(full=self.path=='/history.json'))
        if self.path=='/project_guide.js':
            return self.send((ROOT/'project_guide.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path=='/community.html':
            return self.send((ROOT/'community.html').read_bytes(),'text/html; charset=utf-8')
        if self.path=='/workspace.js':
            return self.send((ROOT/'workspace.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path=='/projects.js':
            return self.send((ROOT/'projects.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path=='/project-library':
            import experiment_library
            return self.send(list(experiment_library.catalog()))
        if self.path=='/project-templates':
            return self.send([plugin.template() for plugin in projects.plugins.values()])
        if self.path=='/welcome.js':
            return self.send((ROOT/'welcome.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path=='/desk.js':
            return self.send((ROOT/'desk.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path in ('/report.html','/evidence.html','/package.zip'):
            file=reports.root/self.path[1:]
            if not file.exists():return self.send_error(404)
            return self.send(file.read_bytes(),'application/zip' if file.suffix=='.zip' else 'text/html; charset=utf-8')
        if self.path=='/roman.json':
            return self.send(json.loads(sky.read_text()) if sky.exists() else None)
        if self.path.startswith('/screen/'):
            name=self.path[len('/screen/'):]
            if name not in sensitivity.PANELS:return self.send_error(404)
            snapshot=frontier.scan(sky.parent.parent/'research.sqlite',name,include_leaders=True)
            result=sensitivity.screen(name,snapshot['leaders'],snapshot['points'])
            return self.send(dict(result,jobs=snapshot['jobs'],checked=snapshot['checked']))
        if self.path.startswith('/frontier/'):
            name=self.path[len('/frontier/'):]
            if name not in research.CONTROLS:return self.send_error(404)
            return self.send(frontier.scan(sky.parent.parent/'research.sqlite',name))
        if self.path=='/comparison.js':
            return self.send((ROOT/'comparison.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path=='/discovery.js':
            return self.send((ROOT/'discovery.js').read_bytes(),'text/javascript; charset=utf-8')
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
        if self.path=='/followup.json':
            path=sky.parent/'followup.json'
            return self.send(json.loads(path.read_text()) if path.exists() else {})
        if self.path=='/spectral.json':return self.send(science.spectral())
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
                if not ((20700000000000<=seed<20701000000000 or m.geo.V2_SEED<=seed<m.geo.V2_LIMIT) and 0<=index<48):raise ValueError()
                if ext=='png':return self.send(m.preview(seed,index),'image/png')
                if ext=='stl':return self.send(m.model(seed,index).export(file_type='stl'),'application/octet-stream')
            except Exception:pass
        self.send_error(404)
    def valid_origin(self):
        origin=self.headers.get('Origin')
        return not origin or origin=='http://'+self.headers['Host']
    def do_POST(self):
        if not self.valid() or self.headers.get('Content-Type')!='application/json' or not self.valid_origin():return self.send_error(403)
        if self.path=='/question-queue':
            if not self.headers.get('Origin'):return self.send_error(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=100000:return self.send_error(413)
                request=json.loads(self.rfile.read(size))
                if not isinstance(request,dict):raise ValueError('Invalid queue request.')
                return self.send(dict(ok=True,**self.server.director.handle(request)))
            except (ValueError,TypeError,KeyError,OverflowError,RecursionError,sqlite3.ProgrammingError) as exc:
                return self.send(dict(ok=False,error=str(exc) if isinstance(exc,ValueError) else 'Invalid queue request.'))
            except sqlite3.Error:
                return self.send(dict(ok=False,error='Queue storage unavailable. Check the coordinator.'))
        if self.path=='/physical':
            if not self.headers.get('Origin'):return self.send_error(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=256000:return self.send_error(413)
                return self.send(physical_study.request(json.loads(self.rfile.read(size))))
            except ValueError as exc:
                return self.send(dict(error=str(exc)))
            except (KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError, physical_study.csv.Error):
                return self.send(dict(error='Check the plan, numeric readings and file format.'))
        booking=self.path.startswith('/project-record/')
        browsing=self.path in ('/project-books','/project-book','/project-note','/project-package','/project-manuscript','/project-cycle')
        if booking or browsing or self.path in ('/project-plan','/project-inspect','/project-run','/project-review','/project-peer','/project-kit','/project-history','/project-import'):
            if not self.headers.get('Origin'):return self.send_error(403)
            if not project_slot.acquire(blocking=False):
                return self.send(dict(error='A project is already running. Try again shortly.'))
            try:
                size=int(self.headers.get('Content-Length','0'))
                reviewing=self.path=='/project-review'
                limit=16000 if reviewing else qwxrk.LIMIT
                qwxrk.require(0<size<=limit,'Invalid project or review size.')
                project=qwxrk.decode(self.rfile.read(size).decode('utf-8-sig'))
                if self.path=='/project-plan':
                    import investigation
                    return self.send(investigation.brief(projects.journal.path.parent,project))
                if booking or browsing:
                    books=study_book.Books(projects.journal.path.parent)
                if browsing:
                    if self.path=='/project-books':
                        return self.send(books.titles())
                    qwxrk.require(isinstance(project,dict) and isinstance(project.get('book'),str),
                                  'Select a notebook.')
                    book_id=project['book']
                    if self.path=='/project-cycle':
                        import research_cycle
                        return self.send(research_cycle.step(books,projects,project))
                    if self.path=='/project-note':
                        books.note(book_id,project)
                    entries=books.read(book_id)
                    import paired_manuscript
                    if self.path=='/project-manuscript':
                        return self.send(paired_manuscript.build(entries,project),'application/zip')
                    if self.path=='/project-package':
                        return self.send(study_book.package(entries),'application/zip')
                    page,markdown=study_book.render(entries)
                    last=next(e for e in reversed(entries) if 'project' in e)
                    latest=next(e for e in reversed(entries) if 'cycle' in e or 'project' in e)
                    return self.send(dict(page=page,markdown=markdown,version=len(entries),
                                          manuscript=paired_manuscript.eligible(last),
                                          cycle=latest.get('cycle'),status=last['kind'],
                                          file=qwxrk.encode(last['project']).decode()))
                if self.path=='/project-import':
                    import dataset_import
                    return self.send(dataset_import.parse(project))
                if self.path in ('/project-peer','/project-kit'):
                    import peer_exchange
                    if self.path=='/project-kit':
                        return self.send(peer_exchange.kit(projects.journal,project),'application/zip')
                    return self.send(peer_exchange.exchange(projects.journal,project))
                if reviewing:
                    qwxrk.require(isinstance(project,dict),'Expected a review.')
                    fingerprint=project.pop('project',None)
                    qwxrk.require(isinstance(fingerprint,str) and len(fingerprint)==64 and
                                  all(c in '0123456789abcdef' for c in fingerprint),'Invalid project ID.')
                    journal=projects.journal
                    history=journal.history(fingerprint)
                    qwxrk.require(any(k in history['counts'] for k in ('computed','match','mismatch')),
                                  'Run the project before adding a review.')
                    journal.annotate(fingerprint,project)
                    return self.send(journal.history(fingerprint))
                if booking:
                    info=books.run(self.path.split('/')[-1],projects,project)
                    if 'error' in info:
                        return self.send(info)
                else:
                    info=projects.process(project,self.path=='/project-run')
                if info.get('status')=='computed':
                    project['expected']=info['result']
                if self.path=='/project-history':
                    return self.send(projects.journal.history(info['sha256'],full=True))
                if project['plugin']=='paired@1' and info.get('status') in ('computed','match'):
                    import paired_stats
                    info['pairedReport']=paired_stats.report(paired_stats.summarize(project['inputs']))[0]
                info['history']=projects.journal.history(info['sha256'])
                return self.send(dict(**info,file=qwxrk.encode(project).decode(),
                                      inputs=qwxrk.encode(project['inputs']).decode()))
            except (ValueError,RecursionError) as exc:
                return self.send(dict(error=str(exc)))
            except Exception:
                traceback.print_exc()
                return self.send(dict(error='Plugin failed. See the coordinator log.'))
            finally:
                project_slot.release()
        if self.path=='/network-desk':
            if not self.headers.get('Origin'):return self.send_error(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=32000:raise ValueError()
                request=json.loads(self.rfile.read(size))
                if not isinstance(request,dict):raise ValueError()
            except ValueError:return self.send_error(400)
            return self.send(networks.handle(request,reports.root))
        if self.path=='/thermal':
            if not self.headers.get('Origin'):return self.send_error(403)
            return self.send(thermal_pilot.post(sky.parent,self))
        if self.path=='/replicate':
            if not self.headers.get('Origin'):return self.send_error(403)
            return replication.respond(self,registry)
        if self.path not in ('/simulate','/build-simulation','/question-campaign','/history-toggle') and self.path not in ('/sensitivity','/toggle','/spectral-run','/citizen-toggle','/research-run','/goal.stl',*tools.POST) and not secrets.compare_digest(self.headers.get('X-Worker',''),key):return self.send_error(403)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<100000:raise ValueError()
            d=json.loads(self.rfile.read(size))
            if self.path=='/spectral-run':return self.send(science.spectral(True))
            if self.path=='/history-toggle':
                history.toggle()
                return self.send(history.state())
            if self.path in ('/simulate','/build-simulation','/question-campaign'):
                if not question_slot.acquire(blocking=False):
                    return self.send(dict(ok=False,error='Another simulation is running. Try again shortly.'))
                try:
                    if self.path=='/question-campaign':
                        result=question_campaign.run(d, self.campaign_index)
                    else:
                        result=freeform.build(d['question']) if self.path=='/build-simulation' else questions.run(d)
                except (ValueError,KeyError,TypeError,OverflowError) as error:
                    return self.send(dict(ok=False,error=str(error) if isinstance(error,ValueError) else 'Invalid experiment settings.'))
                finally:
                    question_slot.release()
                return self.send(dict(ok=True,result=result))
            if self.path=='/sensitivity':
                try:
                    result=sensitivity.compare(d['lab'],d['A'],d['B'])
                except (ValueError,KeyError,TypeError,IndexError,OverflowError):
                    return self.send(dict(ok=False,error='Cannot replay these designs. Select another pair.'))
                return self.send(dict(ok=True,result=result))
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
    if job["name"] in open_math.NAMES:return open_math.run(job)
    if job.get("mission"):return missions.compute(job)
    if job['name']=='conjecture':
        report=voxel_lab.run(job['id'])
        return report['total'],report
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
    ap.add_argument('--missions',action='store_true')
    ap.add_argument('--plugin',action='append',default=[],help='Execute a trusted local project plugin file')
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
    projects.load(args.plugin)
    if not 1 <= port <= 65535:
        ap.error('Choose a port from 1 through 65535.')
    try:
        server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    except OSError as exc:
        ap.error(f'Cannot open local port {port}. Stop the existing lab or choose --port and a separate --data folder. {exc}')
    try:
        init(args.data,args.missions)
        question_director.attach(server,args.data,question_slot)
    except (OSError,sqlite3.Error) as exc:
        server.server_close()
        ap.error(f'Cannot initialize local storage. Check folder permissions and free space. Stop any other coordinator using this folder. {exc}')
    science=observatory.Observatory(sky.parent)
    reports=desk.Desk(args.data)
    tools=workshop.Workshop(db,lock,args.data)
    history=historical.History(args.data)
    threading.Thread(target=history.watch,daemon=True).start()
    threading.Thread(target=formal.watch,args=(db,lock),daemon=True).start()
    print('qwxrk lab',url,flush=True)
    children=[]
    try:
        for i in range(args.workers):
            children.append(subprocess.Popen([sys.executable,str(ROOT/'field.py'),'--worker','Local '+str(i+1),'--port',str(port)],env=dict(os.environ,FIELD_TOKEN=key)))
        if not args.no_browser:webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.director.stop.set()
        for p in children:p.terminate()
        server.server_close()
