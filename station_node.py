"""Fixed numerical station client. Receives data only through a loopback connection."""
import argparse
from functools import lru_cache
from getpass import getpass
import hashlib
from http.client import HTTPConnection
import json
import math
import os
from pathlib import Path
import sys
import time

import numpy
import scipy
import cross_lab as lab
import solver_bench

FILES = (*lab.FILES,'station_node.py')
SIZE = 8


@lru_cache(None)
def version():
    root = Path(__file__).resolve().parent
    hashes = {f:hashlib.sha256((root/f).read_bytes()).hexdigest() for f in FILES}
    return lab.digest(dict(files=hashes,numpy=numpy.__version__,scipy=scipy.__version__))


def compute(job):
    name,method = job['target'],job['method']
    if (job['version']!=version() or name not in lab.LABS or method not in ('primary','independent')
            or job['setting']!=lab.PANELS[name][2][lab.PANELS[name][3]] or len(job['pairs'])!=SIZE):
        raise ValueError('Unsupported station job or software version.')
    scores=[]
    for pair in job['pairs']:
        if len(pair)!=2:
            raise ValueError('Expected matched pairs.')
        values=[]
        for v in pair:
            low,high=lab.research.BOUNDS[name]
            if len(v)!=len(low) or any(type(x) is not int or not a<=x<=b for x,a,b in zip(v,low,high)):
                raise ValueError('Invalid design.')
            value=float(solver_bench.methods(name,v,job['setting'])[method]())
            if not math.isfinite(value):
                raise ValueError('Non-finite score.')
            values.append(value)
        scores.append(values)
    return scores


def send(port,key,body):
    connection=HTTPConnection('127.0.0.1',port,timeout=20)
    try:
        connection.request('POST','/work',lab.encode(body).encode(),
                           {'Content-Type':'application/json','Authorization':'Bearer '+key})
        response=connection.getresponse()
        if response.status!=200:
            raise ValueError('Coordinator refused request. Check the station key and tunnel.')
        data=json.loads(response.read(500000))
        if 'error' in data:
            raise ValueError(data['error'])
        return data
    finally:
        connection.close()


def worker(port,key,watch):
    pending=None
    retries=0
    while True:
        try:
            reply=send(port,key,pending or dict(op='claim',version=version()))
            retries=0
        except (OSError,TimeoutError):
            retries+=1
            if retries>5:
                raise
            time.sleep(min(10,2**retries))
            continue
        if pending:
            print('Recorded batch',pending['batch'],pending['method'],flush=True)
            pending=None
            continue
        job=reply.get('job')
        if not job:
            print(reply['state'],flush=True)
            if not watch or reply['state'] in ('Complete','Disputed'):
                return
            time.sleep(5)
            continue
        pending={k:job[k] for k in ('run','batch','method','lease','version')}
        pending.update(op='submit',scores=compute(job))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8751)
    parser.add_argument('--watch',action='store_true',help='Wait for more work in this campaign.')
    args=parser.parse_args()
    key=os.environ.pop('QWX_STATION_KEY',None) or getpass('Private station key: ')
    try:
        worker(args.port,key,args.watch)
    except (OSError,ValueError) as exc:
        sys.exit(str(exc))
