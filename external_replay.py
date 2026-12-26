"""Offline computational replay. Run inside the extracted research package."""
import argparse
import hashlib
import json
import math
import platform
from datetime import datetime, timezone
from pathlib import Path


def diff(a,b,path=''):
    if type(a) in (float,int) and type(b) in (float,int):
        if math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-10):
            return
    elif type(a)==type(b):
        if isinstance(a,dict) and a.keys()==b.keys():
            for k in a:
                yield from diff(a[k],b[k],path+'/'+str(k))
            return
        if isinstance(a,list) and len(a)==len(b):
            for i,(x,y) in enumerate(zip(a,b)):
                yield from diff(x,y,path+'/'+str(i))
            return
        if a==b:
            return
    yield path or '/'


def verify(root,lean=False,advanced=False):
    def read(name):
        return json.loads((root/name).read_bytes())
    manifest=read('SHA256.json')
    failed=[]
    for name,expected in manifest.items():
        path=(root/name).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            failed.append(name)
    receipt=dict(format='qwxrk-replay/1',created=datetime.now(timezone.utc).isoformat(),
                 manifest=hashlib.sha256((root/'SHA256.json').read_bytes()).hexdigest(),
                 python=platform.python_version(),system=platform.system(),fileErrors=failed,
                 formal='not run',passed=False)
    if failed or not {'inputs.json','results.json','summary.json','benchmarks.json','solver_bench.py','replicate.py'}<=manifest.keys():
        return receipt
    import numpy,scipy,replicate,solver_bench
    inputs=read('inputs.json')
    expected=read('results.json')
    # Compare the same serialized representation as results.json (tuples become arrays).
    actual=json.loads(json.dumps(replicate.analyze(inputs),allow_nan=False))
    benchmarks=solver_bench.suite(inputs)
    mismatches=list(diff(expected,actual))
    def outcomes(suite):
        return {name:[(r['label'],r['passed']) for r in run['rows']] for name,run in suite.items()}
    if outcomes(read('benchmarks.json'))!=outcomes(benchmarks):
        mismatches.append('/benchmarks')
    if 'challenges.json' in manifest:
        import blind_challenges
        import challenge_targets
        try:
            receipt['challengeModules']=blind_challenges.replay(inputs,read('challenges.json'))
            challenge_targets.verify(inputs,read('challenges.json'))
        except ValueError as exc:
            mismatches.append('/challenges/'+str(exc))
    receipt['advanced']='not run'
    if 'cross_lab.py' in manifest or 'cross_lab.json' in manifest:
        try:
            import cross_lab
            data=read('cross_lab.json')
            if cross_lab.digest(data)!=read('challenges.json')['crossLabSHA256']:
                raise ValueError('Transfer archive fingerprint mismatch.')
            receipt['crossLabComparisons']=cross_lab.replay(data)
        except (ImportError,OSError,KeyError,TypeError,ValueError,ArithmeticError) as exc:
            mismatches.append('/cross-lab/'+str(exc))
    if 'falsification.py' in manifest or 'falsification.json' in manifest:
        if not {'falsification.py','falsification.json'}<=manifest.keys():
            mismatches.append('/falsification/incomplete')
        else:
            import falsification
            try:
                receipt['falsificationCases']=falsification.replay(inputs,read('falsification.json'))
            except (ValueError,ArithmeticError) as exc:
                mismatches.append('/falsification/'+str(exc))
    if advanced:
        import advanced_solvers
        current,_=advanced_solvers.run(inputs,read('challenges.json'))
        mismatches.extend(diff(read('advanced.json'),current,'/advanced'))
        receipt['advanced']={k:current[k]['status'] for k in ('thermal','lattice') if k in current}
        for name,status in receipt['advanced'].items():
            if status!='passed':
                mismatches.append('/advanced/'+name+'/'+status)
    receipt.update(snapshot=read('summary.json')['snapshot'],numpy=numpy.__version__,scipy=scipy.__version__,
                   differenceCount=len(mismatches),firstDifferences=mismatches[:50],
                   benchmarks={k:dict(total=v['total'],failed=v['failed'],
                                      failures=[r['label'] for r in v['rows'] if not r['passed']])
                               for k,v in benchmarks.items()})
    if lean:
        import proof_bundle
        receipt['formal']='matched' if proof_bundle.replay(root) else 'unconfirmed'
    receipt['passed']=bool(benchmarks) and not mismatches and all(v['passed'] for v in benchmarks.values()) and receipt['formal']!='unconfirmed'
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--lean',action='store_true')
    parser.add_argument('--advanced',action='store_true')
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    receipt=verify(root,args.lean,args.advanced)
    output=root/'replay-receipt.json'
    output.write_text(json.dumps(receipt,indent=2))
    print(output,'PASS' if receipt['passed'] else 'REVIEW')
    raise SystemExit(int(not receipt['passed']))
