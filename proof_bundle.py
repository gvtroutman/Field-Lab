"""Regenerate Lean claims from typed snapshot data and audit the kernel output."""
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from proof_rules import MODELS, SPECIAL, REPORT_MODELS, REPORT_TACTICS

RULES = {**MODELS, **REPORT_MODELS}

HOME = Path(os.getenv('FIELD_LEAN_HOME', 'D:/FieldLabTools'))
MATH = Path(os.getenv('FIELD_MATHLIB', HOME/'mathlib4'))
LEAN = os.getenv('FIELD_LEAN') or str(HOME/'lean-4.19.0-windows/bin/lean.exe')
if not Path(LEAN).is_file():
    LEAN = shutil.which('lean')
ALLOWED = {'propext', 'Quot.sound', 'Classical.choice'}
SCOPES = {
    'thermal':'Twelve fin heights sum to at most 108 cells.',
    'water':'Every routing row has thirteen steps in the range -1 to 1, with ten rows.',
    'network':'Each edge connects different sites among the twelve sites.',
    'lattice':'Each bar joins different nodes among the sixteen nodes.',
    'acoustic':'The four radii, depths and neck lengths lie within the search bounds.',
    'emergence':'Every rule index is a possible neighbor count, from zero to eight.',
    'shape':'Vertex, face and handle counts satisfy the connected closed triangular surface identity.',
    'color':'Both RGB inputs obey the first cone response bound.',
    'wise':'The observation times span a positive interval and match the point count.',
    'tess':'Transit duration is positive and shorter than the period.',
    'galaxy':'The feature count is bounded by a positive total response count.',
    'roman':'The selected match index lies within the neighbor list.',
    'red':'All four fluxes are positive, as required for the color logarithms.',
}


def natural(x):
    if type(x) is not int or not 0 <= x < 2**63:
        raise ValueError('Expected a bounded natural number')
    return str(x)


def rational(x):
    if type(x) not in (int,float):
        raise ValueError('Expected numeric measurement')
    f = Fraction(str(x))
    return f.numerator, f.denominator


def bounds(values, lo, hi):
    if any(type(x) is not int or abs(x)>10000 for x in values):
        raise ValueError('Invalid integer vector')
    return f'({values} : List Int).all (fun x => decide ({lo} <= x ∧ x <= {hi})) = true'


def proposition(name, r):
    p = r.get('params', {})
    if name=='thermal':
        v = p['heights']
        yield f'{len(v)} = 12'
        yield bounds(v,0,9)
        yield f'({v} : List Nat).sum <= 108'
    elif name=='water':
        yield f'{len(r["view"])} = 10'
        for row in r['view']:
            yield f'{len(row)} = 13'
            yield bounds(row,-1,1)
    elif name in ('network','lattice'):
        limit = 12 if name=='network' else 16
        yield f'0 < {len(r["view"])}'
        edges=', '.join(f'({natural(a)}, {natural(b)})' for a,b in r['view'])
        yield (f'([{edges}] : List (Nat × Nat)).all '
               f'(fun e => decide (e.1 < {limit} ∧ e.2 < {limit} ∧ e.1 ≠ e.2)) = true')
    elif name=='acoustic':
        for field,lo,hi in [('radius',2,8),('depth',20,100),('neck',3,30)]:
            yield f'{len(p[field])} = 4'
            yield bounds(p[field],lo,hi)
    elif name=='emergence':
        yield bounds(p['birth']+p['survival'],0,8)
    elif name=='shape':
        yield f'2 * {natural(r["vertices"])} + 4 * {natural(r["handles"])} = {len(r["faces"])} + 4'
    elif name=='color':
        for key in ('a','b'):
            if not re.fullmatch('#[0-9a-fA-F]{6}',r[key]):
                raise ValueError('Invalid RGB')
            x,y,z = bytes.fromhex(r[key][1:])
            yield f'314*{x} + 640*{y} + 46*{z} <= 1000*255'
    elif name in ('wise','tess'):
        if name=='wise':
            dates=r['mjd']
            yield f'{len(dates)} = {len(r["points"])}'
            a,b=rational(min(dates))
            c,d=rational(max(dates))
        else:
            a,b=rational(r['duration'])
            c,d=rational(r['period'])
            yield f'(0 : Int) < {a}'
        yield f'({a} : Int) * {d} < ({c} : Int) * {b}'
    elif name=='galaxy':
        n=natural(r['responseCount'])
        yield f'0 < {n} ∧ {natural(r["featureCount"])} <= {n}'
    elif name=='roman':
        yield f'{natural(r["matched"])} < {len(r["neighbors"])}'
    elif name=='red':
        yield f'{len(r["flux"])} = 4'
        for f in r['flux']:
            yield f'(0 : Int) < {rational(f)[0]}'
    else:
        raise ValueError('Unknown module')


def generate(name, cases):
    if name not in SCOPES or not cases:
        raise ValueError('No supported cases')
    claims={}
    if name in RULES:
        claims['model_'+name]=(RULES[name][1],SPECIAL.get(name,REPORT_TACTICS.get(name,'omega')))
    for i,row in enumerate(cases,1):
        terms=' ∧\n    '.join('('+term+')' for term in proposition(name,row))
        claims[f'case_{name}_{i}']=(': '+terms,'decide')
    code=''.join(f'\ntheorem {key} {statement} := by\n  {tactic}\n#print axioms {key}\n'
                 for key,(statement,tactic) in claims.items())
    return code,list(claims)


HEADER='import Mathlib.Data.Nat.Basic\nset_option maxRecDepth 4096\nset_option maxHeartbeats 1000000\n'


def audit(log, names):
    found={}
    for name in names:
        pattern=r"^'"+re.escape(name)+r"' (?:does not depend on any axioms|depends on axioms: \[([^\]]*)\])$"
        matches=re.findall(pattern,log,re.M)
        if len(matches)!=1:
            return None
        axioms=sorted(a.strip() for a in matches[0].split(',') if a.strip())
        if not set(axioms)<=ALLOWED:
            return None
        found[name]=axioms
    return found if 'sorry' not in log else None


def environment():
    if not LEAN or not (MATH/'.lake/build/lib/lean/Mathlib/Data/Nat/Basic.olean').is_file():
        return None
    version=subprocess.check_output([LEAN,'--version'],timeout=10,text=True).strip()
    try:
        revision=subprocess.check_output(['git','-C',str(MATH),'rev-parse','HEAD'],
                                         stderr=subprocess.DEVNULL,timeout=10,text=True).strip()
    except (OSError,subprocess.SubprocessError):
        revision=None
        # Packaged coordinators may have Lean but no git executable on PATH.
        try:
            head=(MATH/'.git/HEAD').read_text().strip()
            if re.fullmatch(r'ref: refs/[A-Za-z0-9_./-]+',head) and '..' not in head:
                head=(MATH/'.git'/head[5:]).read_text().strip()
            if re.fullmatch('[a-f0-9]{40}',head):
                revision=head
        except OSError:
            pass
    return dict(lean=version,mathlib=revision,toolchain=(MATH/'lean-toolchain').read_text().strip())


def compile_claims(code,names):
    paths=[MATH,*sorted((MATH/'.lake/packages').glob('*'))]
    env=dict(os.environ,LEAN_PATH=os.pathsep.join(str(p/'.lake/build/lib/lean') for p in paths))
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp)/'Claims.lean').write_bytes(code.encode())
        run=subprocess.run([LEAN,'-j1','Claims.lean'],cwd=tmp,env=env,timeout=45,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
    return (audit(run.stdout,names) if run.returncode==0 else None),run.stdout


def build(inputs):
    try:
        tools=environment()
    except (OSError,subprocess.SubprocessError):
        tools=None
    modules={}
    sources={}
    for name,study in inputs['studies'].items():
        row=modules[name]=dict(status='unavailable',scope=SCOPES.get(name),cases=len(study['cases']),
                               inputSHA256=hashlib.sha256(json.dumps(study,sort_keys=True,allow_nan=False).encode()).hexdigest(),
                               model=RULES[name][0] if name in RULES else None)
        try:
            body,claims=generate(name,study['cases'])
        except (ValueError,TypeError,KeyError,OverflowError):
            row.update(status='invalid input')
            continue
        sources[name]=body
        row.update(claims=claims,sha256=hashlib.sha256((HEADER+body).encode()).hexdigest())

    def run(group):
        names=[c for key in group for c in modules[key]['claims']]
        try:
            axioms,log=compile_claims(HEADER+''.join(sources[k] for k in group),names)
        except (OSError,subprocess.SubprocessError) as e:
            for key in group:
                modules[key].update(status='unavailable',error=type(e).__name__)
            return
        if axioms is None and len(group)>1:
            # Isolate a failed module without marking unrelated claims as checked.
            mid=len(group)//2
            run(group[:mid])
            run(group[mid:])
            return
        for key in group:
            row=modules[key]
            if axioms is None:
                row.update(status='failed',log=log[:4000])
            else:
                row.update(status='checked',axioms={c:axioms[c] for c in row['claims']})

    if tools and sources:
        run(list(sources))
    return dict(environment=tools,modules=modules),{k:HEADER+v for k,v in sources.items()}


def replay(folder):
    saved=json.loads((folder/'proofs.json').read_text())
    inputs=json.loads((folder/'inputs.json').read_text())
    result,sources=build(inputs)
    ok=bool(sources) and result['modules'].keys()==saved['modules'].keys()
    for name,row in result['modules'].items():
        path=folder/'proofs'/(name+'.lean')
        matches=(name in sources and path.is_file() and path.read_bytes()==sources[name].encode()
                 and row==saved['modules'].get(name))
        print(name,row['status'],'matches archive' if matches else 'archive mismatch')
        ok=ok and matches and row['status']=='checked'
    if saved['environment']!=result['environment']:
        print('Toolchain differs from archive')
        ok=False
    return ok


if __name__=='__main__':
    sys.exit(0 if replay(Path(__file__).resolve().parent) else 1)
