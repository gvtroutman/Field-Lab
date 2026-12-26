"""Typed proof templates. Model output never becomes executable Lean source."""
from pathlib import Path
import hashlib
import ipaddress
import investigations
import research_team
import relations
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
IMPORT = 'import Mathlib.Data.Nat.Basic\n'
RAYS = (ROOT/'proofs'/'Rays.lean').read_text(encoding='utf8').split('#print axioms')[0]
HOME = Path(os.getenv('FIELD_LEAN_HOME', 'D:/FieldLabTools'))
MATH = Path(os.getenv('FIELD_MATHLIB', HOME/'mathlib4'))
LEAN = os.getenv('FIELD_LEAN') or str(HOME/'lean-4.19.0-windows/bin/lean.exe')
if not Path(LEAN).is_file():
    LEAN = shutil.which('lean')
local_file = ROOT/'data'/'ai.local.json'
local_ai = json.loads(local_file.read_text(encoding='utf-8-sig')) if local_file.exists() else {}
AI = os.getenv('FIELD_AI_URL', local_ai.get('url','')).rstrip('/')
MODEL = os.getenv('FIELD_AI_MODEL', local_ai.get('model',''))
TEAM = (local_ai.get('team') is True and AI==local_ai.get('url') and MODEL==research_team.BASE)
runtime = dict(roles=research_team.ROLES if TEAM else {},role='',message='Waiting for the first search batch',
               ai='Waiting for '+MODEL if AI and MODEL else 'Unconfigured', version='')

from proof_rules import MODELS, SPECIAL

GEOMETRY = {
 'identity': ('Surface area equals twice footprint plus twice gaps',
    '(rs : Rays) : area rs = 2 * footprint rs + 2 * extra rs', 'exact rayIdentity rs'),
 'area': ('Equal footprints and gaps imply equal surface areas',
    '(r s : Rays) (f : footprint r = footprint s) (g : extra r = extra s) : area r = area s',
    'rw [rayIdentity, rayIdentity s, f, g]'),
 'gaps': ('Equal footprints and surface areas imply equal gap counts',
    '(r s : Rays) (f : footprint r = footprint s) (a : area r = area s) : extra r = extra s',
    'have h := rayIdentity r\n  have k := rayIdentity s\n  omega')
}


def geometry_key(rule):
    if rule.get('area_coefficients') == [2, 2]:
        return 'identity'
    if rule.get('inputs') == ['views', 'gaps'] and rule['determines']=='area':
        return 'area'
    if rule.get('inputs') == ['views', 'area'] and rule['determines']=='gaps':
        return 'gaps'


def source(statement, tactic, rays=False):
    extra = relations.LEAN if rays=='contacts' else ''
    return IMPORT + (RAYS if rays else '') + extra + '\ntheorem fieldClaim ' + statement + ' := by\n  ' + tactic + '\n#print axioms fieldClaim\n'


def check(code):
    if not LEAN or not (MATH/'.lake/build/lib/lean/Mathlib/Data/Nat/Basic.olean').exists():
        raise RuntimeError('Lean or Mathlib unavailable')
    paths = [MATH, *sorted((MATH/'.lake/packages').glob('*'))]
    env = dict(os.environ, LEAN_PATH=os.pathsep.join(str(p/'.lake/build/lib/lean') for p in paths))
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder)/'Claim.lean'
        file.write_text(code, encoding='utf8')
        result = subprocess.run([LEAN, '-j1', str(file)], cwd=folder, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=25, encoding='utf8', errors='replace')
    log = result.stdout.replace(str(file), 'Claim.lean')
    match = re.search(r"'fieldClaim' depends on axioms: \[([^\]]*)\]", log)
    clean = "'fieldClaim' does not depend on any axioms" in log
    if match:
        clean = set(match[1].split(', ')) <= {'propext', 'Quot.sound', 'Classical.choice'}
    return result.returncode == 0 and clean and 'sorry' not in log, log[:4000]

def setup(db):
    relations.setup(db)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS research_steps(
      id INTEGER PRIMARY KEY,batch INTEGER,model TEXT,claim TEXT,action TEXT,result TEXT,created REAL,feedback TEXT);
    CREATE TABLE IF NOT EXISTS claims(
      id TEXT PRIMARY KEY, lab TEXT, title TEXT, status TEXT, origin TEXT,
      batch INTEGER, witness TEXT, novelty TEXT DEFAULT 'Unassessed');
    CREATE TABLE IF NOT EXISTS proof_attempts(
      id INTEGER PRIMARY KEY, claim TEXT, digest TEXT, source TEXT, accepted INTEGER,
      log TEXT, version TEXT, created REAL, UNIQUE(claim,digest,version));
    """)


def state(db):
    rows = db.execute("""SELECT c.id,c.lab,c.title,c.status,c.origin,c.batch,c.novelty,
        (SELECT count(*) FROM proof_attempts WHERE claim=c.id),
        (SELECT id FROM proof_attempts WHERE claim=c.id ORDER BY accepted DESC,id DESC LIMIT 1)
        FROM claims c ORDER BY c.rowid""")
    keys = ('key','lab','title','status','origin','batch','novelty','attempts','file')
    return dict(runtime, relations=relations.report(db), recent=investigations.steps(db,latest=True), claims=[dict(zip(keys,row)) for row in rows])


def archive(db):
    result = state(db)
    result["relation_checks"] = [dict(zip(('claim','tool','seed','batch','tested'),row))
                                 for row in db.execute('SELECT * FROM relation_checks ORDER BY rowid')]
    result["experiments"] = investigations.steps(db)
    result['attempts'] = [dict(zip(('id','claim','sha256','source','accepted','log','version','created'),r))
                          for r in db.execute('SELECT * FROM proof_attempts ORDER BY id')]
    result['counterexamples'] = {k:json.loads(w) for k,w in db.execute(
        'SELECT id,witness FROM claims WHERE witness IS NOT NULL')}
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def validate_endpoint():
    url = urlsplit(AI)
    local = url.hostname in ('127.0.0.1','localhost','::1')
    pinned = (not local and AI == local_ai.get('url') and
              ipaddress.ip_address(url.hostname) in ipaddress.ip_network('100.64.0.0/10'))
    if (url.scheme != 'http' or not (local or pinned) or url.username is not None
            or url.query or url.fragment):
        raise ValueError('Expected local AI URL')
    return bool(pinned)


def suggest(prompt,model=None):
    pinned=validate_endpoint()
    model=model or MODEL
    payload = dict(model=model, temperature=0.3, max_tokens=256)
    # This Qwen checkpoint can spend the entire chat budget before emitting JSON.
    # Prefill the answer in its native completion template instead.
    direct = pinned and model in ('qwen3.5-9b-deepseek-v4-flash','qwen3-coder-30b-a3b-instruct',
                                  'qwen3.6-27b','gemma-4-31b-it','qwen/qwen4-35b-a3b')
    if direct:
        prefix = '{"op":"'
        if model=='gemma-4-31b-it':
            payload.update(prompt='<|turn>user\n'+prompt+'<turn|>\n<|turn>model\n'+prefix,
                           stop=['}', '<turn|>'])
        else:
            payload.update(prompt='<|im_start|>user\n'+prompt+'<|im_end|>\n'
                       '<|im_start|>assistant\n<think>\n\n</think>\n\n'+prefix,
                       stop=['}', '<|im_end|>'])
    else:
        payload.update(messages=[dict(role='user',content=prompt)])
    endpoint = '/completions' if direct else '/chat/completions'
    req = Request(AI+endpoint, json.dumps(payload).encode(), {'Content-Type':'application/json'})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=20) as response:
        choice = json.loads(response.read(65536))['choices'][0]
    text = prefix+choice['text']+'}' if direct else choice['message']['content']
    return json.loads(text)


def proposal(previous):
    # Small finite hypothesis language. Never evaluate model-provided code.
    options = [(op,a,b) for a,b in [(2,0),(2,1),(2,3),(1,2),(3,2),(0,2)]
               for op in ('>=','<=')]
    if AI and MODEL:
        try:
            answer = suggest('Propose an area bound for finite binary voxel rays. Footprint counts nonempty '
                'rays, gaps count intervening empty intervals. Area equals 2*footprint + 2*gaps. Return only JSON {"op":">=","a":2,"b":1,'
                '"plan":"rewrite"} for area op a*footprint + b*gaps. op is >= or <=, coefficients '
                'integers 0 to 4. Plan is rewrite or omega. Choose a new nontrivial bound. '
                'Exclude (2,2), already proven, and these prior claims: '+str(previous))
            op,a,b = (answer[k] for k in ('op','a','b'))
            if answer.get('plan') not in ('rewrite','omega'):
                raise ValueError('Invalid plan')
            if op not in ('>=','<=') or any(type(x)!=int or not 0<=x<=4 for x in (a,b)):
                raise ValueError('Invalid coefficients')
            runtime['ai'] = MODEL
            if (op,a,b) not in previous and (a,b) not in ((0,0),(2,2)):
                return (op,a,b), MODEL, answer.get('plan')=='omega'
        except Exception as exc:
            runtime['ai'] = 'Unavailable or invalid response ('+type(exc).__name__+')'
    return next(((o,'Rule search',False) for o in options if o not in previous), None)


def screen(batch, expr):
    from voxel_lab import samples
    from conjectures import measure, shapes
    from check_geometry import scan
    from itertools import chain
    op,a,b = expr
    for cells in chain(shapes(5),samples(batch)):
        r = measure(cells)
        rhs = a*r['footprint'] + b*r['gaps']
        if (r['area'] < rhs if op=='>=' else r['area'] > rhs):
            if scan(cells)!=r:
                raise ValueError('Disagreement on counterexample')
            return dict(cells=cells, **r)


def register(db,key,lab,title,origin,batch,status,witness=None):
    db.execute('''INSERT OR IGNORE INTO claims(id,lab,title,status,origin,batch,witness)
                  VALUES(?,?,?,?,?,?,?)''',
               (key,lab,title,status,origin,batch,json.dumps(witness) if witness else None))


def prove(db,lock,key,statement,tactics,rays):
    with lock:
        if db.execute("SELECT 1 FROM claims WHERE id=? AND status IN ('Formally proven','Disproven')",(key,)).fetchone():
            return
    for tactic in dict.fromkeys(tactics):
        with lock:
            if db.execute("""SELECT 1 FROM settings WHERE enabled=0 AND
                    name IN ('conjecture',(SELECT lab FROM claims WHERE id=?))""",(key,)).fetchone():
                return
        code = source(statement,tactic,rays)
        digest = hashlib.sha256(code.encode()).hexdigest()
        version = runtime['version']
        with lock:
            if db.execute('SELECT status FROM claims WHERE id=?',(key,)).fetchone()[0]=='Disproven':
                return
            row = db.execute('SELECT accepted FROM proof_attempts WHERE claim=? AND digest=? AND version=?',
                             (key,digest,version)).fetchone()
        if row:
            if row[0]:
                return
            continue
        runtime['message'] = 'Checking '+key
        passed,log = check(code)
        with lock,db:
            db.execute('INSERT OR IGNORE INTO proof_attempts VALUES(NULL,?,?,?,?,?,?,?)',
                       (key,digest,code,passed,log,version,time.time()))
            if passed:
                db.execute("UPDATE claims SET status='Formally proven' WHERE id=? AND status!='Disproven'",(key,))
                return


def cycle(db,lock,last):
    with lock:
        enabled = dict(db.execute('SELECT name,enabled FROM settings'))
        if not enabled.get('conjecture'):
            runtime['message']='Paused'
            return last
        history = json.loads(db.execute("SELECT data FROM leaders WHERE name='conjecture'").fetchone()[0])
        batch = db.execute("SELECT max(id) FROM jobs WHERE name='conjecture' AND n IS NOT NULL").fetchone()[0]
        present = {name for name, in db.execute("SELECT name FROM leaders WHERE data!='[]'")}
    if batch is None or batch==last:
        return last
    with lock:
        refuted={k for k, in db.execute("SELECT id FROM claims WHERE status='Disproven'")}
    for item in history:
        if 'refuted' in item:
            rule = item['rule']
            key = geometry_key(rule) or 'voxel '+json.dumps(rule,sort_keys=True)
            title = (' and '.join(rule['inputs'])+' determine '+rule['determines']
                     if 'inputs' in rule else str(rule))
            if key not in refuted:
                with lock,db:
                    saved = db.execute("SELECT results FROM jobs WHERE name='conjecture' AND id=?",
                                       (item['refuted'],)).fetchone()
                    evidence = next(r['evidence'] for r in json.loads(saved[0])['results'] if r['rule']==rule)
                    register(db,key,'shape',title,'Voxel search',item['refuted'],'Disproven',evidence)
                    db.execute("UPDATE claims SET status='Disproven',batch=?,witness=? WHERE id=?",
                               (item['refuted'],json.dumps(evidence),key))
            continue
        key = geometry_key(item['rule'])
        if not key:
            continue
        title,statement,tactic = GEOMETRY[key]
        with lock,db:
            register(db,key,'shape',title,'Voxel search',item['first'],'Experimentally supported')
        if enabled.get('shape'):
            prove(db,lock,key,statement,[tactic],True)
    for lab,(title,statement) in MODELS.items():
        if lab in present and enabled.get(lab):
            with lock,db:
                register(db,lab,lab,title,'Model lemma',None,'Conjectured')
            prove(db,lock,lab,statement,['omega',SPECIAL.get(lab,'omega')],False)
    if not enabled.get('shape'):
        return batch
    fresh=batch//50!=last//50
    extended=TEAM and fresh and (last<0 or batch//100%2==0)
    if batch>0 and batch//25!=last//25:
        relations.explore(db,lock,batch,defer=extended)
    preferred = None
    if batch>0:
        with lock:
            known = [(op,int(a),int(b)) for (key,) in db.execute("SELECT id FROM claims WHERE id LIKE 'bound %'")
                     for _,op,a,b in [key.split()]]
        if AI and MODEL and batch//50!=last//50:
            if TEAM:
                try:
                    specialists=last<0 or batch//100!=last//100
                    if extended or not research_team.remaining({'bound %s %d %d'%v for v in known}):
                        relations.team_round(db,lock,batch,specialists)
                    else:
                        research_team.run(db,lock,batch,specialists=specialists)
                except research_team.Paused:
                    runtime['message']='Paused'
                    return batch
                except Exception as exc:
                    runtime['ai']='Team unavailable: '+str(exc)[:160]
            else:
                investigations.investigate(db,lock,batch,suggest,MODEL)
        if not TEAM and len(known)<12:
            candidate = proposal(known)
            if candidate:
                expr,origin,first = candidate
                op,a,b = expr
                key = f'bound {op} {a} {b}'
                if not first:
                    preferred = key
                title = f'Area {op} {a} x footprint + {b} x gaps'
                with lock,db:
                    register(db,key,'shape',title,origin,batch,'Conjectured')
    with lock:
        pending = list(db.execute("SELECT id FROM claims WHERE id LIKE 'bound %' AND status IN ('Conjectured','Experimentally supported')"))
    for (key,) in pending:
        _,op,a,b = key.split()
        witness = screen(batch,(op,int(a),int(b)))
        with lock,db:
            db.execute('UPDATE claims SET status=?,batch=?,witness=? WHERE id=?',
                ('Disproven' if witness else 'Experimentally supported', batch,
                 json.dumps(witness) if witness else None,key))
        if not witness and not TEAM and not (AI and MODEL and runtime['ai']==MODEL):
            statement = f'(rs : Rays) : area rs {op} {a} * footprint rs + {b} * extra rs'
            tactics = ['omega','rw [rayIdentity]\n  omega']
            if key == preferred:
                tactics.reverse()
            prove(db,lock,key,statement,tactics,True)
    runtime['message']='Watching for new claims'
    return batch


def watch(db,lock):
    last = -1
    while True:
        try:
            if not runtime['version']:
                if not LEAN:
                    raise RuntimeError('Lean unavailable')
                version = subprocess.check_output([LEAN,'--version'],text=True,timeout=10).strip()
                toolchain=(MATH/'lean-toolchain').read_text().strip()
                commit=subprocess.check_output(['git','-C',str(MATH),'rev-parse','HEAD'],text=True,timeout=10).strip()
                runtime['version']=version+' / Mathlib '+commit+' / '+toolchain
            last = cycle(db,lock,last)
            time.sleep(5)
        except Exception as exc:
            runtime['message']='Retrying in 60 seconds. '+str(exc)[:150]
            time.sleep(60)
