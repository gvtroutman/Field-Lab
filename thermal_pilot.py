"""Local thermal pilot. Raw readings never feed back into search scores."""
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import random
import secrets
import sqlite3
import statistics
from contextlib import closing
from scipy.stats import t

ROOT=Path(__file__).resolve().parent/'thermal_lab'
HEADER=['pair','part','minute','base_C','ambient_C','power_W','loss_W']
VERSION='thermal-pilot/1'


def now():
    return datetime.now(timezone.utc).isoformat()


def design():
    data=json.loads((ROOT/'design.json').read_text())
    for name,part in data['parts'].items():
        if hashlib.sha256((ROOT/(name+'.stl')).read_bytes()).hexdigest()!=part['sha256']:
            raise ValueError('Coupon file differs from its design record')
    return data


def create(notes):
    if not isinstance(notes,str) or not 15<=len(notes.strip())<=3000:
        raise ValueError('Describe the material, instruments, calibration and fixture before registration.')
    data=design()
    seed=secrets.randbits(32)
    orders=[['flat','finned'],['finned','flat']]*3
    random.Random(seed).shuffle(orders)
    a,b=(data['parts'][key]['scores'] for key in ('flat','finned'))
    return dict(id=secrets.token_hex(8),version=VERSION,registered=now(),notes=notes,
                protocol=(ROOT/'protocol.md').read_text(encoding='utf8'),design=data,
                analysisSHA256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                predictedPct=100*(b[0]/a[0]-1),sensitivityPct=100*(b[1]/a[1]-1),
                seed=seed,orders=orders)


def template(plan):
    buf=io.StringIO()
    writer=csv.writer(buf)
    writer.writerow(HEADER)
    for i,pair in enumerate(plan['orders'],1):
        for part in pair:
            for minute in range(5):
                writer.writerow([i,part,minute,'','','',''])
    return buf.getvalue()


def analyze(plan,raw):
    expected=list(csv.reader(io.StringIO(template(plan))))
    rows=list(csv.reader(io.StringIO(raw.lstrip('\ufeff')),strict=True))
    if len(rows)!=len(expected) or rows[0]!=HEADER:
        raise ValueError('Use the registered template with all 60 readings.')
    grouped={}
    for line,(row,key) in enumerate(zip(rows[1:],expected[1:]),2):
        if len(row)!=7 or row[:3]!=key[:3]:
            raise ValueError(f'Line {line} does not match the registered order.')
        try:
            values=list(map(float,row[3:]))
        except ValueError:
            raise ValueError(f'Line {line} needs four numeric measurements.') from None
        base,ambient,power,loss=values
        if not all(map(math.isfinite,values)) or not (-273.15<ambient<base and 0<=loss<power<1e6):
            raise ValueError(f'Line {line} requires base above ambient and power above nonnegative fixture loss.')
        grouped.setdefault((row[0],row[1]),[]).append(values)
    issues=[]
    pairs=[]
    for i in range(1,7):
        results={}
        for part in ('flat','finned'):
            values=grouped[str(i),part]
            base,air,power,loss=zip(*values)
            rise=[a-b for a,b in zip(base,air)]
            net=[p-l for p,l in zip(power,loss)]
            if (max(rise)-min(rise)>.5 or max(air)-min(air)>.5 or
                max(net)-min(net)>.05*statistics.mean(net) or min(rise)<9 or max(rise)>11):
                issues.append(f'Pair {i} {part} outside stability or temperature limits')
            volume=plan['design']['parts'][part]['volume_mm3']/1000
            results[part]=dict(ambient=statistics.mean(air),rise=statistics.mean(rise),
                               conductancePerCm3=statistics.mean(net)/statistics.mean(rise)/volume)
        a,b=results['flat'],results['finned']
        if abs(a['ambient']-b['ambient'])>1 or abs(a['rise']-b['rise'])>.5:
            issues.append(f'Pair {i} unmatched thermal conditions')
        results['gainPct']=100*(b['conductancePerCm3']/a['conductancePerCm3']-1)
        pairs.append(results)
    gains=[p['gainPct'] for p in pairs]
    mean=statistics.mean(gains)
    margin=float(t.ppf(.975,5))*statistics.stdev(gains)/math.sqrt(6)
    verdict='Inconclusive'
    if issues:
        verdict='Protocol deviation'
    elif margin==0:
        verdict='No observed spread - check precision'
    elif mean-margin>0:
        verdict='Positive direction'
    elif mean+margin<0:
        verdict='Reversed direction'
    return dict(pairs=pairs,meanPct=mean,interval95=[mean-margin,mean+margin],
                errorPoints=mean-plan['predictedPct'],issues=issues,verdict=verdict)


def request(folder,body):
    with closing(sqlite3.connect(folder/'thermal.sqlite',timeout=10)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS pilots(id TEXT PRIMARY KEY, record TEXT)')
        db.execute('BEGIN IMMEDIATE')
        op=body.get('op')
        if op=='list':
            return [json.loads(row[0]) for row in db.execute('SELECT record FROM pilots ORDER BY rowid DESC')]
        if op=='create':
            plan=create(body.get('notes'))
            record=dict(plan=plan,template=template(plan))
            db.execute('INSERT INTO pilots VALUES(?,?)',(plan['id'],json.dumps(record)))
            return record
        if op!='submit' or body.get('measured') is not True:
            raise ValueError('Confirm that the readings were physically measured.')
        row=db.execute('SELECT record FROM pilots WHERE id=?',(body['id'],)).fetchone()
        if not row:
            raise ValueError('Unknown study')
        record=json.loads(row[0])
        if 'raw' in record:
            raise ValueError('Study already closed')
        plan=record['plan']
        if plan['analysisSHA256']!=hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
            raise ValueError('Analysis code changed since registration.')
        raw=body['raw']
        if not isinstance(raw,str) or not isinstance(body['log'],str) or not body['log'].strip():
            raise ValueError('Supply the run log and readings.')
        result=analyze(plan,raw)
        record.update(raw=raw,log=body['log'],result=result,closed=now(),measured=True)
        db.execute('UPDATE pilots SET record=? WHERE id=?',(json.dumps(record,allow_nan=False),plan['id']))
        return record


def kit():
    from zipfile import ZipFile,ZIP_DEFLATED
    buf=io.BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as archive:
        archive.write(Path(__file__),'thermal_pilot.py')
        archive.writestr('README.txt','Install Python 3.12 and SciPy. Run python thermal_pilot.py and open http://127.0.0.1:8746/thermal. Keep the data folder. Replay an exported record with python thermal_pilot.py RECORD.json. Read thermal_lab/protocol.md before testing.')
        for name in ['flat.stl','finned.stl','design.json','protocol.md','index.html']:
            archive.write(ROOT/name,'thermal_lab/'+name)
    return buf.getvalue()


def asset(path):
    if path=='/thermal/kit.zip':
        return kit(),'application/zip'
    if path=='/thermal':
        return (ROOT/'index.html').read_bytes(),'text/html; charset=utf-8'
    if path in ('/thermal/flat.stl','/thermal/finned.stl','/thermal/protocol.md'):
        file=ROOT/path.split('/')[-1]
        return file.read_bytes(),'text/plain' if file.suffix=='.md' else 'model/stl'


def post(folder,handler):
    try:
        size=int(handler.headers.get('Content-Length','0'))
        if not 0<size<=100000:raise ValueError('Maximum request size is 100 KB.')
        body=json.loads(handler.rfile.read(size))
        if not isinstance(body,dict):raise ValueError('Expected an object.')
        return request(folder,body)
    except (ValueError,KeyError,TypeError,ArithmeticError,csv.Error) as exc:
        return dict(error=str(exc))


def serve(folder,port):
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    folder.mkdir(exist_ok=True,parents=True)
    host=f'127.0.0.1:{port}'
    class Pilot(BaseHTTPRequestHandler):
        def reply(self,body,mime):
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get('Host')!=host:return self.send_error(403)
            result=asset('/thermal' if self.path=='/' else self.path)
            if not result:return self.send_error(404)
            body,mime=result
            if mime.startswith('text/html'):
                body=body.replace(b'href="/#research"',b'href="http://127.0.0.1:8731/#research"')
            self.reply(body,mime)

        def do_POST(self):
            if (self.path!='/thermal' or self.headers.get('Host')!=host or
                self.headers.get('Origin')!='http://'+host or self.headers.get('Content-Type')!='application/json'):
                return self.send_error(403)
            data=post(folder,self)
            self.reply(json.dumps(data).encode(),'application/json')

    with ThreadingHTTPServer(('127.0.0.1',port),Pilot) as server:
        print('Thermal pilot at http://'+host+'/thermal',flush=True)
        server.serve_forever()


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('record',nargs='?',type=Path)
    parser.add_argument('--port',type=int,default=8746)
    parser.add_argument('--data',type=Path,default=ROOT.parent/'data')
    args=parser.parse_args()
    if not args.record:
        serve(args.data,args.port)
        raise SystemExit
    record=json.loads(args.record.read_text(encoding='utf8'))
    result=analyze(record['plan'],record['raw'])
    print(json.dumps(result,indent=2))
    raise SystemExit(int(result!=record['result']))
