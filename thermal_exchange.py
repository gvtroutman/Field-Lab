"""Offline thermal replication and disclosure-limited release drafts."""
import base64
import csv
from datetime import datetime
import hashlib
import io
import json
import math
from pathlib import Path
import random
import sys
from zipfile import ZipFile, ZIP_DEFLATED

import thermal_pilot as pilot

PREFIX='qwxrk-thermal-round/1 '


def require(ok,message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,indent=2).encode()


def fixed():
    plan=pilot.create('Protocol reference only')
    return {k:plan[k] for k in ('version','protocol','design','analysisSHA256','predictedPct','sensitivityPct')}


def protocol():
    return dict(question='Does the six-fin specimen improve heat transfer per nominal volume?',
                unit='%',direction='higher',goal=0,
                method=PREFIX+digest(encode(fixed()))+
                '\nSix new print pairs per team. Mean paired percent gain with a 95% t interval. '
                'Return raw readings with the offline kit. Report deviations and negative outcomes.')


def bundle(files):
    files['SHA256.json']=encode({k:digest(v) for k,v in files.items()})
    buf=io.BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        for name,data in files.items():
            z.writestr(name,data)
    return buf.getvalue()


def common():
    with ZipFile(io.BytesIO(pilot.kit())) as kit:
        files={n:kit.read(n) for n in kit.namelist() if n!='README.txt'}
    files['thermal_exchange.py']=Path(__file__).read_bytes()
    files['requirements.txt']=(Path(__file__).parent/'requirements.txt').read_bytes()
    return files


def team_kit(invite=None):
    files=common()
    if invite:
        require(invite['plan']==protocol(),'Protocol version changed. Use the original kit.')
        files['invitation.json']=encode(invite)
    files['README.txt']=b"""qwxrk lab | External thermal replication | Private working copy

Read thermal_lab/protocol.md and inspect the source before running anything.
Use Python 3.12 in a clean environment. Install SciPy from the listed requirements.
Run python thermal_pilot.py and open http://127.0.0.1:8746/thermal on this computer.
Register before data collection. Use your own specimens, fixture and measurements.
Return deviations and negative results too. Keep the original logs and registration.
Export the closed record. Stop the server with Ctrl+C.

For an invited round, keep invitation.json private. Run
python thermal_exchange.py return RECORD.json
Confirm independent collection and the data permissions. Send contribution.json
privately to the coordinator. It contains the invitation credential, setup notes,
run log and all readings. No network upload is performed. A public draft can
include numeric readings without names or free text only with permission.
Without an invitation this is a practice kit. No result is submitted.
"""
    return bundle(files)


def verify_record(record,created):
    require(isinstance(record,dict) and record.get('measured') is True,'A closed measured study is required.')
    try:
        p=record['plan']
        require(all(p[k]==v for k,v in fixed().items()),'Different design, protocol or analysis version.')
        require(datetime.fromisoformat(created)<=datetime.fromisoformat(p['registered'])<=
                datetime.fromisoformat(record['closed'])<=datetime.fromisoformat(pilot.now()),
                'Register after the invitation and close before submission.')
        require(type(p['seed']) is int and 0<=p['seed']<2**32,'Invalid randomization seed.')
        orders=[['flat','finned'],['finned','flat']]*3
        random.Random(p['seed']).shuffle(orders)
        require(p['orders']==orders and record['template']==pilot.template(p),'Incorrect schedule.')
        require(isinstance(p['id'],str) and len(p['id'])==16 and isinstance(p['notes'],str)
                and len(p['notes'].strip())>=15 and isinstance(record['log'],str) and record['log'].strip(),
                'Missing registration or run log.')
        require(isinstance(record['raw'],str) and len(record['raw'])<=100000,'Missing or oversized CSV.')
        result=pilot.analyze(p,record['raw'])
        require(same(result,record['result']),'Reported analysis disagrees with raw readings.')
        encode(result)
        return result
    except (KeyError,IndexError,TypeError,ArithmeticError,AttributeError,csv.Error) as exc:
        raise ValueError('Invalid thermal record.') from exc


def same(a,b):
    if isinstance(a,dict):
        return isinstance(b,dict) and a.keys()==b.keys() and all(same(v,b[k]) for k,v in a.items())
    if isinstance(a,list):
        return isinstance(b,list) and len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if isinstance(a,float):
        return type(b) in (int,float) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)
    return type(a)==type(b) and a==b


def readings(raw):
    return [[int(i),part,int(m),*map(float,nums)] for i,part,m,*nums in
            list(csv.reader(io.StringIO(raw.lstrip('\ufeff'))))[1:]]


def fingerprint(record):
    return digest(encode(sorted(row[3:] for row in readings(record['raw']))))


def release(r):
    require(r['closed'] and r['plan']==protocol(),'A closed matching thermal round is required.')
    files=common()
    rows=[]
    for i,team in enumerate(r['teams'],1):
        if not team['submitted']:
            continue
        require(team['consent'] is True,'All contributing teams must permit sharing numeric readings.')
        record=team['record']
        result=verify_record(record,r['created'])
        rows.append(dict(code=f'Lab-{i:02}',orders=record['plan']['orders'],
                         readings=readings(record['raw']),result=result))
    require(len(rows)>=2,'At least two returns required.')
    dataset=dict(format='qwxrk-thermal-release/1',plan=protocol(),invited=len(r['teams']),teams=rows)
    files['dataset.json']=encode(dataset)
    files['report.md']=report(dataset).encode()
    files['README.txt']=b"""qwxrk lab | Thermal replication | Local publication draft
Read report.md and thermal_lab/protocol.md. Inspect scripts before running.
Install Python 3.12 and SciPy. Run python thermal_exchange.py replay
to check the manifest and recompute each result from the numeric readings.
Hashes check file consistency only. Names, dates, logs, private notes and
credentials are excluded. Retain the private archive for methods review.
Before release, verify team independence, consent, calibration, deviations,
attribution, licensing and disclosure risk. Obtain independent expert review.
No submission, peer review or publication is implied by this archive.
"""
    return bundle(files)


def report(dataset):
    lines=['# qwxrk lab | Thermal replication draft','',dataset['plan']['question'],'',
           f"{len(dataset['teams'])} of {dataset['invited']} teams returned measurements.",
           'The model predicts a 13.98% improvement. Each team reports six paired comparisons.',
           'Intervals are per team. Independence is self-reported. No pooled claim is made.','',
           '| Team | Mean gain | 95% interval | Outcome |','|---|---:|---|---|']
    for row in dataset['teams']:
        r=row['result']
        a,b=r['interval95']
        lines.append(f"| {row['code']} | {r['meanPct']:.3f}% | {a:.3f}% to {b:.3f}% | {r['verdict']} |")
    lines.extend(['','Review all protocol deviations in dataset.json. Intervals exclude systematic calibration errors.',
                  'This pilot cannot establish general model validity or originality. Expert review pending.'])
    return '\n'.join(lines)


def replay(root):
    manifest=json.loads((root/'SHA256.json').read_bytes())
    for name,expected in manifest.items():
        path=(root/name).resolve()
        require(path.is_relative_to(root.resolve()) and digest(path.read_bytes())==expected,'Manifest mismatch.')
    d=json.loads((root/'dataset.json').read_bytes())
    require(d['plan']==protocol() and len(d['teams'])>=2,'Protocol mismatch.')
    for row in d['teams']:
        buf=io.StringIO()
        csv.writer(buf).writerows([pilot.HEADER,*row['readings']])
        result=pilot.analyze(dict(fixed(),orders=row['orders']),buf.getvalue())
        require(same(result,row['result']),'Analysis mismatch.')
    require(report(d).encode()==(root/'report.md').read_bytes(),'Report mismatch.')
    print('Replayed',len(d['teams']),'teams.')


if __name__=='__main__':
    root=Path(__file__).resolve().parent
    if sys.argv[1:]==['replay']:
        replay(root)
    elif len(sys.argv)==3 and sys.argv[1]=='return':
        invite=json.loads((root/'invitation.json').read_bytes())
        record=json.loads(Path(sys.argv[2]).read_bytes())
        verify_record(record,invite['created'])
        require(input('Did your team independently collect these measurements? [yes/no] ')=='yes','Independent measurements required.')
        consent=input('Allow publication of coded numeric readings without names or notes? [yes/no] ')=='yes'
        invite.update(format='thermal-return/1',record=record,independent=True,consent=consent)
        (root/'contribution.json').write_bytes(encode(invite))
        print('Private contribution.json created. Share only with your coordinator.')
    else:
        raise SystemExit('Use return RECORD.json or replay')
