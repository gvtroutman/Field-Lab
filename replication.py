"""Private coordinator and optional, submission-only Field Trials relay."""
import argparse
import base64
import datetime
import json
import math
import re
import secrets
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
LIMIT = 4_000_000


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def string(value, maximum):
    return (isinstance(value, str) and bool(value.strip()) and
            len(value.encode('utf-16-le')) <= maximum * 2 and '\0' not in value)


def number(value):
    return type(value) in (float, int) and abs(value) <= 1e100 and math.isfinite(value)


def protocol(p):
    check(isinstance(p, dict) and set(p) == {'question','unit','direction','goal','method'}
          and string(p['question'], 240) and string(p['unit'], 40) and string(p['method'], 3000)
          and p['direction'] in ('higher','lower') and number(p['goal']) and p['goal'] >= 0,
          'Invalid study protocol.')
    return p


def observations(rows):
    check(isinstance(rows, list) and 1 <= len(rows) <= 5000, 'Supply 1–5,000 pairs.')
    seen = set()
    for row in rows:
        check(isinstance(row, list) and len(row) == 4, 'Invalid observation.')
        site, pair, a, b = row
        check(all(string(v,100) and v == v.strip() and not re.search(r'[\r\n\t]',v)
                  for v in (site,pair)) and number(a) and number(b), 'Invalid pair IDs or measurements.')
        check((site,pair) not in seen, 'Repeated site and pair.')
        seen.add((site,pair))
    check(len({s for s,_ in seen}) <= 100, 'Maximum 100 sites per team.')
    return json.dumps(rows, ensure_ascii=False, allow_nan=False, separators=(',',':'))


class Registry:
    def __init__(self, folder):
        self.path = Path(folder)/'replication.sqlite'
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rounds(
                    id TEXT PRIMARY KEY, plan TEXT NOT NULL, created TEXT NOT NULL, closed TEXT);
                CREATE TABLE IF NOT EXISTS teams(
                    token TEXT PRIMARY KEY, round_id TEXT NOT NULL REFERENCES rounds(id),
                    name TEXT NOT NULL, submitted TEXT, observations TEXT, note TEXT,
                    UNIQUE(round_id,name));
                CREATE TABLE IF NOT EXISTS thermal_returns(
                    token TEXT PRIMARY KEY, study TEXT UNIQUE, fingerprint TEXT UNIQUE,
                    record TEXT NOT NULL, consent INTEGER NOT NULL);
            """)

    def request(self, body, public=False):
        check(isinstance(body,dict), 'Expected a JSON object.')
        op = body.get('op')
        with closing(sqlite3.connect(self.path,timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN IMMEDIATE' if op in ('create','submit','close') else 'BEGIN')
            if op in ('join','submit'):
                token = body.get('token')
                check(string(token,64), 'Invalid invitation.')
                row = db.execute("""SELECT * FROM teams JOIN rounds ON round_id=id
                                    WHERE token=?""",(token,)).fetchone()
                check(row is not None, 'Invitation not found.')
                plan = json.loads(row['plan'])
                thermal=plan['method'].startswith('qwxrk-thermal-round/')
                check(not thermal or not public,'Thermal studies require the offline kit.')
                if op == 'join':
                    return dict(id=row['id'],team=row['name'],plan=plan,
                                submitted=row['submitted'],closed=row['closed'])
                check(not row['closed'], 'This round has closed.')
                check(not row['submitted'], 'This team has already submitted.')
                check(body.get('id') == row['id'] and body.get('team') == row['name']
                      and protocol(body.get('plan')) == plan, 'Invitation or protocol mismatch.')
                check(body.get('independent') is True, 'Confirm independent collection.')
                if thermal:
                    import thermal_exchange as exchange
                    check(body.get('format')=='thermal-return/1' and plan==exchange.protocol()
                          and type(body.get('consent')) is bool,'Invalid thermal contribution.')
                    record=body.get('record')
                    exchange.verify_record(record,row['created'])
                    try:
                        db.execute('INSERT INTO thermal_returns VALUES(?,?,?,?,?)',
                                   (token,record['plan']['id'],exchange.fingerprint(record),
                                    exchange.encode(record).decode(),body['consent']))
                    except sqlite3.IntegrityError:
                        raise ValueError('Repeated study or measurement set. Check independence.')
                    submitted=now()
                    db.execute('UPDATE teams SET submitted=? WHERE token=?',(submitted,token))
                    return dict(submitted=submitted,team=row['name'])
                note = body.get('note')
                check(string(note,1000), 'Describe how the data were collected.')
                data = observations(body.get('rows'))
                submitted = now()
                db.execute('UPDATE teams SET submitted=?,observations=?,note=? WHERE token=?',
                           (submitted,data,note,token))
                return dict(submitted=submitted,team=row['name'])
            check(not public, 'Only invitations and contributions are accepted here.')
            if op in ('accuracy-list','accuracy-create','accuracy-view','accuracy-export'):
                import thermal_accuracy
                return thermal_accuracy.request(db, body)
            if op == 'list':
                return [dict(id=r['id'],question=json.loads(r['plan'])['question'],
                             created=r['created'],closed=r['closed'])
                        for r in db.execute('SELECT * FROM rounds ORDER BY rowid DESC')]
            rid = body.get('id')
            if op in ('create','thermal-create'):
                if op=='thermal-create':
                    import thermal_exchange
                    plan=thermal_exchange.protocol()
                else:
                    plan = protocol(body.get('plan'))
                    check(not plan['method'].startswith('qwxrk-thermal-round/'),'Use a thermal round.')
                names = body.get('teams')
                check(isinstance(names,list) and 2 <= len(names) <= 20 and
                      all(string(n,50) and n == n.strip() and not re.search(r'[\r\n\t]',n)
                          for n in names) and len(set(n.casefold() for n in names)) == len(names),
                      'Give 2–20 teams distinct names of up to 50 characters.')
                rid = secrets.token_hex(12)
                db.execute('INSERT INTO rounds VALUES(?,?,?,NULL)',(rid,json.dumps(plan),now()))
                db.executemany('INSERT INTO teams(token,round_id,name) VALUES(?,?,?)',
                               [(secrets.token_urlsafe(32),rid,n) for n in names])
            check(op in ('create','thermal-create','thermal-kit','release','view','close') and string(rid,24), 'Unknown round.')
            r = db.execute('SELECT * FROM rounds WHERE id=?',(rid,)).fetchone()
            check(r is not None, 'Unknown round.')
            teams = db.execute('SELECT * FROM teams WHERE round_id=? ORDER BY rowid',(rid,)).fetchall()
            closed = r['closed']
            plan=json.loads(r['plan'])
            thermal=plan['method'].startswith('qwxrk-thermal-round/')
            if op=='thermal-kit':
                import thermal_exchange
                t=next((t for t in teams if t['name']==body.get('team')),None)
                check(thermal and not closed and t and not t['submitted'],'No open invitation.')
                invite=dict(id=rid,team=t['name'],token=t['token'],plan=plan,created=r['created'])
                return base64.b64encode(thermal_exchange.team_kit(invite)).decode()
            if op == 'close':
                received = [t['name'] for t in teams if t['submitted']]
                check(not closed and len(received)>=2, 'At least two submissions are required.')
                check(received == body.get('received'), 'Roster changed. Refresh before closing.')
                closed = now()
                db.execute('UPDATE rounds SET closed=? WHERE id=?',(closed,rid))
            result = []
            for t in teams:
                item = dict(team=t['name'],submitted=t['submitted'])
                if closed and t['submitted'] and thermal:
                    data=db.execute('SELECT record,consent FROM thermal_returns WHERE token=?',(t['token'],)).fetchone()
                    item.update(record=json.loads(data['record']),consent=bool(data['consent']),independent=True)
                elif closed and t['submitted']:
                    item.update(rows=json.loads(t['observations']),note=t['note'],independent=True)
                elif not closed and not t['submitted']:
                    item.update(token=t['token'])
                result.append(item)
            archive=dict(format='thermal-round/1' if thermal else 'field-round/1',id=rid,plan=plan,
                         created=r['created'],closed=closed,teams=result)
            if op=='release':
                import thermal_exchange
                check(thermal and closed,'Close the thermal round before drafting.')
                return base64.b64encode(thermal_exchange.release(archive)).decode()
            return archive


def page(host=False):
    trials = (ROOT/'trials.html').read_text(encoding='utf-8-sig')
    if host:
        template = (ROOT/'replication.html').read_text(encoding='utf8')
        style = trials.split('<style>',1)[1].split('</style>',1)[0]
        analysis = trials.split('<script id="analysis">',1)[1].split('</script>',1)[0]
        return template.replace('/*STYLE*/',style).replace('/*ANALYSIS*/',analysis).encode()
    return trials.replace("default-src 'none';", "default-src 'none'; connect-src 'self';").encode()


def respond(handler, registry, public=False):
    try:
        size = int(handler.headers.get('Content-Length','0'))
        check(0 < size <= LIMIT, 'Request too large or empty.')
        body = json.loads(handler.rfile.read(size).decode('utf8'))
        result = registry.request(body,public)
        return handler.send(dict(ok=True,result=result))
    except (ValueError,RecursionError) as exc:
        return handler.send(dict(ok=False,error=str(exc)[:240]))
    except sqlite3.Error:
        return handler.send(dict(ok=False,error='Registry unavailable. Refresh and retry.'))


class Relay(BaseHTTPRequestHandler):
    """Loopback upstream for an HTTPS proxy. No coordinator routes."""
    def log_message(self, *args):
        # pythonw has no stderr. Keep participant requests out of access logs.
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def send(self, data):
        html = isinstance(data,bytes)
        if not html:
            data = json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8' if html else 'application/json')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/trials.html':
            return self.send(page())
        self.send_error(404)

    def do_POST(self):
        if (self.path != '/replicate' or self.headers.get('Origin') != self.server.origin
                or self.headers.get('Content-Type') != 'application/json'):
            return self.send_error(403)
        respond(self,self.server.registry,True)


class LocalCoordinator(Relay):
    """Separate loopback host for the replication workspace. Never used by the relay."""
    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:
            return self.send_error(403)
        if self.path in ('/','/replication'):
            return self.send(page(host=True))
        if self.path=='/accuracy':
            return self.send((ROOT/'thermal_lab/accuracy.html').read_bytes())
        if self.path=='/reviews':
            return self.send((ROOT/'scientific_review.html').read_bytes())
        super().do_GET()

    def do_POST(self):
        if (self.path not in ('/replicate','/reviews') or self.headers.get('Host')!=self.server.host
                or self.headers.get('Origin')!='http://'+self.server.host
                or self.headers.get('Content-Type')!='application/json'):
            return self.send_error(403)
        if self.path=='/reviews':
            import scientific_review
            try:
                size=int(self.headers.get('Content-Length','0'))
                check(0<size<=LIMIT,'Empty or oversized request.')
                body=json.loads(self.rfile.read(size))
                if isinstance(body,dict) and body.get('op')=='manuscript':
                    import manuscript
                    rid=scientific_review.text(body.get('id'),64)
                    data=manuscript.download(self.server.registry.path.parent,rid)
                    return self.send(dict(ok=True,result=base64.b64encode(data).decode()))
                result=scientific_review.request(self.server.registry.path.parent,body)
                return self.send(dict(ok=True,result=result))
            except (ValueError,RecursionError) as exc:
                return self.send(dict(ok=False,error=str(exc)[:240]))
            except (OSError,KeyError,TypeError,sqlite3.Error,scientific_review.BadZipFile):
                return self.send(dict(ok=False,error='Review data unavailable. Check the evidence and request.'))
        respond(self,self.server.registry)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=ROOT/'data')
    parser.add_argument('--port',type=int,default=8732)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--origin',help='Public HTTPS origin of the proxy')
    mode.add_argument('--coordinator',action='store_true',help='Private loopback coordinator without a relay')
    args = parser.parse_args()
    if args.coordinator:
        args.data.mkdir(parents=True,exist_ok=True)
        with ThreadingHTTPServer(('127.0.0.1',args.port),LocalCoordinator) as server:
            server.registry=Registry(args.data)
            server.host='127.0.0.1:'+str(server.server_port)
            print('Private replication workspace at http://'+server.host,flush=True)
            server.serve_forever()
        raise SystemExit
    origin = urlsplit(args.origin)
    if (origin.scheme != 'https' or not origin.hostname or origin.username is not None
            or args.origin != 'https://'+origin.netloc):
        parser.error('Use an HTTPS origin without a path or trailing slash.')
    args.data.mkdir(parents=True,exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1',args.port),Relay) as server:
        server.origin = args.origin
        server.registry = Registry(args.data)
        print('Submission relay listening on loopback port',args.port,flush=True)
        server.serve_forever()
