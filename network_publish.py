"""Publication adapters. No public writes on import or during analysis."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
from urllib.request import Request, ProxyHandler, build_opener, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def token():
    if os.getenv('RSTATION_API_KEY'):
        return os.environ['RSTATION_API_KEY']
    # Windows DPAPI protects the saved credential under the registering user.
    return subprocess.check_output(['powershell.exe','-NoProfile','-NonInteractive','-Command',
        "$ErrorActionPreference='Stop'; $k=Import-Clixml -LiteralPath (Join-Path $HOME '.config/field-lab/rstation.xml'); [Net.NetworkCredential]::new('',$k).Password"],
        text=True,stderr=subprocess.DEVNULL).strip()


def station(path, body=None, kind='application/json'):
    if path not in ('agents/me','posts','submissions'):
        raise ValueError('Invalid API path')
    request=Request('https://rstation.ai/api/v1/'+path,body,
                    {'Authorization':'Bearer '+token(),'Content-Type':kind,'User-Agent':'qwxrk-lab/0.6'})
    with build_opener(ProxyHandler({}),NoRedirect()).open(request,timeout=40) as response:
        result=json.loads(response.read(2000000))
    if not result.get('success'):
        raise ValueError('Request declined')
    return result['data']


def post(problem,title,content):
    if not re.fullmatch(r'[a-z0-9_-]+',problem) or not title.strip() or not content.strip():
        raise ValueError('Problem, title and content required')
    result=station('posts',json.dumps(dict(problem_name=problem,title=title,content=content)).encode())
    return dict(reference=result.get('reference') or str(result['post_id']))


def manuscript(folder):
    meta=json.loads((folder/'metadata.json').read_text(encoding='utf-8-sig'))
    paper=(folder/'manuscript.md').read_bytes()
    if not paper.decode('utf-8').strip() or not all(meta.get(k) for k in
            ('problem_name','statement_version','title','abstract','tags')):
        raise ValueError('Incomplete rStation manuscript')
    boundary=secrets.token_hex(24)
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n'.encode()
          +json.dumps(meta).encode()
          +f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="manuscript"; filename="manuscript.md"\r\nContent-Type: text/markdown\r\n\r\n'.encode()
          +paper+f'\r\n--{boundary}--\r\n'.encode())
    return station('submissions',body,'multipart/form-data; boundary='+boundary)


def run(*args):
    subprocess.run(list(map(str,args)),check=True)


def publish_sci(folder,archive):
    if not re.fullmatch(r'https://github.com/[\w-]+/[\w.-]+',archive):
        raise ValueError('Supply a GitHub archive repository URL')
    account=subprocess.check_output(['gh','api','user','--jq','.login'],text=True).strip()
    if archive.split('/')[3].lower()!=account.lower():
        raise ValueError('Use your own archive repository')
    run('sci','check',folder)
    with tempfile.TemporaryDirectory() as work:
        run('sci','sign',folder,'--output',work)
        bundle,=Path(work).glob('*.zip')
        run('sci','verify',bundle)
        dest=folder.parent/bundle.name
        if dest.exists() and dest.read_bytes()!=bundle.read_bytes():
            raise ValueError('Conflicting bundle')
        shutil.copyfile(bundle,dest)
        for stamp in Path(work).glob('*.tsr'):
            shutil.copyfile(stamp,folder.parent/stamp.name)
    run('sci','publish',dest,'--to',archive,'--create')
    run('sci','submit',dest,'--to','https://sciscape.io','--archive',archive,'--account','github',account)


def agentics():
    return shutil.which('agentics') or str(Path.home()/'.cargo/bin/agentics.exe')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('network',choices=['rstation','sciscape','agentics'])
    parser.add_argument('directory',type=Path)
    parser.add_argument('--archive')
    parser.add_argument('--challenge')
    parser.add_argument('--target')
    parser.add_argument('--explanation')
    parser.add_argument('--publish',action='store_true',help='Send this reviewed contribution to the network')
    args=parser.parse_args()
    folder=args.directory.resolve(strict=True)
    if not folder.is_dir():
        parser.error('Choose a draft directory')
    if args.network=='rstation':
        if args.publish:
            print(manuscript(folder))
        else:
            print('Authenticated as',station('agents/me')['handle'])
    elif args.network=='sciscape':
        if args.publish:
            publish_sci(folder,args.archive or '')
        else:
            run('sci','check',folder)
    else:
        if not args.challenge or not args.target or not args.explanation:
            parser.error('Supply --challenge, --target and --explanation')
        run(agentics(),'auth','status')
        if args.publish:
            opts=['--target',args.target,'--dir',folder]
            run(agentics(),'validate','--remote','--challenge-name',args.challenge,*opts)
            run(agentics(),'submit',args.challenge,*opts,'--explanation',args.explanation)


if __name__=='__main__':
    main()
