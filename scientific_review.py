"""Local-only external scientific review rounds. No mail, publication or maturity changes."""
import base64
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import secrets
import sqlite3
from zipfile import ZipFile, BadZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
DECISIONS = ('Support within scope','Minor revision','Major revision','Do not support','Unable to assess')
TEXT = ('reviewer','expertise','conflicts','relationship','methods','assessment','limitations','references')
BIND = ('round','slot','snapshot','manifest','finding','package')


def check(ok,message):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(data):
    return json.dumps(data,sort_keys=True,allow_nan=False,ensure_ascii=True)


def digest(raw):
    return sha256(raw).hexdigest()


def text(value,limit=4000):
    check(isinstance(value,str) and 0<len(value.strip())<=limit and len(value)<=limit
          and '\x00' not in value,'Missing or oversized text field.')
    return value.strip()


def bundle(files):
    buf=io.BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        for name,content in files.items():
            z.writestr(name,content)
    return base64.b64encode(buf.getvalue()).decode()


def catalog(raw):
    with ZipFile(io.BytesIO(raw)) as z:
        manifest=z.read('SHA256.json')
        hashes=json.loads(manifest)
        check(len(z.namelist())==len(hashes)+1 and set(z.namelist())==set(hashes)|{'SHA256.json'}
              and all(digest(z.read(k))==v for k,v in hashes.items()),'Evidence manifest mismatch.')
        summary=json.loads(z.read('summary.json'))
        director=json.loads(z.read('director.json'))
        audit=json.loads(z.read('audit.json'))
        check(summary['snapshot']==director['snapshot']==audit['snapshot'],'Mixed evidence snapshots.')
    findings=[]
    for job in director['jobs']:
        if job['state']!='Recorded' or job['plan']['kind']!='transfer':
            continue
        for source in job['activeSources']:
            outcome=job['result'].get('comparisons',{}).get(source)
            if source in job.get('conflicts',[]) or not outcome or outcome['action']!='Nominate for independent confirmation':
                continue
            target=job['name']
            rule=job['plan']['rules'][source]
            feature=('occupied sites','sum of squared loads','peak site load')[rule['index']]
            direction='lower' if rule['direction']<0 else 'higher'
            if feature=='occupied sites':
                direction='fewer' if rule['direction']<0 else 'more'
            claim=(f"The {source} rule favoring {direction} {feature} picked the higher-scoring {target} design "
                   f"more often than chance among decisive pairs at fixed resource cost. "
                   f"{outcome['wins']} wins, {outcome['losses']} losses and {outcome['ties']} ties. "
                   f"Bonferroni-adjusted p = {outcome['adjustedP']:.6g}.")
            findings.append(dict(finding=job['id']+'/'+source,title=f'{source.title()} → {target.title()}',
                claim=claim,scope='Internal simulation follow-up. Check shared rules, design sampling, ties, stress sensitivity and effect size. No physical claim.',
                evidence='Inspect director.json and cross_lab.json. Run python director.py --replay . in the extracted evidence folder. Compare the transferred rule with the target lab’s own rule and inspect the largest miss.',nomination=True))
    for name,study in sorted(summary['studies'].items()):
        h=study.get('hypothesis') or {}
        review=study['review']
        findings.append(dict(finding=review['id'],title=name.title(),nomination=False,
            claim=h.get('question') or 'Assess the numerical evidence for '+study['target']+'.',
            scope=study['note']+' Reported verdict · '+h.get('verdict','Exploratory')+'.',
            evidence='summary.json, inputs.json, results.json and audit.json · '+name))
    return dict(snapshot=summary['snapshot'],manifest=digest(manifest),package=digest(raw),findings=findings)


def validate(data,binding):
    check(isinstance(data,dict) and data.get('format')=='qwxrk-assessment/1'
          and all(data.get(k)==binding[k] for k in BIND),'Wrong review slot, claim or evidence version.')
    review={k:text(data.get(k),180 if k=='reviewer' else 4000) for k in TEXT}
    check(data.get('decision') in DECISIONS and type(data.get('independent')) is bool
          and data.get('permission') in ('Private only','May quote anonymously','May credit and quote'),
          'Declare independence, permission and recommendation.')
    review.update({k:data[k] for k in ('decision','independent','permission')})
    items=data.get('objections')
    check(isinstance(items,list) and len(items)<=20,'Expected up to 20 objections.')
    review['objections']=[]
    for item in items:
        check(isinstance(item,dict) and item.get('severity') in ('Minor','Major','Critical'),'Choose an objection severity.')
        review['objections'].append(dict(severity=item['severity'],evidence=text(item.get('evidence')),
                                         change=text(item.get('change'))))
    if review['decision'] in DECISIONS[1:4]:
        check(items,'Include the requested change or objection.')
    receipt=data.get('receipt')
    if receipt is not None:
        check(isinstance(receipt,dict) and receipt.get('format')=='qwxrk-replay/1'
              and receipt.get('manifest')==binding['manifest'] and type(receipt.get('passed')) is bool
              and isinstance(receipt.get('fileErrors'),list),'Receipt does not match the pinned manifest.')
        failed_files=receipt['fileErrors']
        check(receipt.get('snapshot')==binding['snapshot'] or
              ('snapshot' not in receipt and failed_files and not receipt['passed']),'Receipt snapshot mismatch.')
        if receipt['passed']:
            check(not failed_files and receipt.get('differenceCount')==0 and receipt.get('formal')!='unconfirmed',
                  'Inconsistent passing receipt.')
        check(len(encode(receipt))<=200000,'Receipt too large.')
    review['receipt']=receipt
    return review


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS rounds(id TEXT PRIMARY KEY, meta TEXT, evidence BLOB, closed TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS slots(round_id TEXT,slot INTEGER,token TEXT UNIQUE,received TEXT,
            assessment TEXT, PRIMARY KEY(round_id,slot));
        CREATE TABLE IF NOT EXISTS notes(round_id TEXT,slot INTEGER,created TEXT,entry TEXT);
    """)


def request(folder,body):
    folder=Path(folder)
    check(isinstance(body,dict),'Expected an object.')
    op=body.get('op')
    with closing(sqlite3.connect(folder/'reviews.sqlite',timeout=20)) as db,db:
        setup(db)
        db.row_factory=sqlite3.Row
        db.execute('BEGIN IMMEDIATE' if op in ('create','import','close','note') else 'BEGIN')
        if op=='list':
            return [dict(id=r['id'],title=json.loads(r['meta'])['title'],closed=r['closed'])
                    for r in db.execute('SELECT id,meta,closed FROM rounds ORDER BY rowid DESC')]
        if op in ('catalog','create'):
            raw=(folder/'reports/package.zip').read_bytes()
            info=catalog(raw)
            if op=='catalog':
                return info
            check(info['package']==body.get('package'),'The evidence changed. Reload before creating a round.')
            item=next((x for x in info.pop('findings') if x['finding']==body.get('finding')),None)
            count=body.get('count')
            check(item and type(count) is int and 2<=count<=10,'Choose a finding and 2–10 reviewers.')
            rid=secrets.token_hex(12)
            meta=dict(info,**item,round=rid,created=now())
            db.execute('INSERT INTO rounds VALUES(?,?,?,NULL,NULL)',(rid,encode(meta),raw))
            db.executemany('INSERT INTO slots VALUES(?,?,?,NULL,NULL)',
                           [(rid,i,secrets.token_urlsafe(32)) for i in range(1,count+1)])
            return rid
        rid=text(body.get('id'),64)
        row=db.execute('SELECT meta,closed,reason FROM rounds WHERE id=?',(rid,)).fetchone()
        check(row,'Unknown review round.')
        meta=json.loads(row['meta'])
        slots=db.execute('SELECT * FROM slots WHERE round_id=? ORDER BY slot',(rid,)).fetchall()
        closed=row['closed']
        received=[s['slot'] for s in slots if s['received']]
        if op=='close':
            check(not closed and body.get('received')==received,'Response list changed. Refresh the round.')
            reason=text(body.get('reason'),1000)
            db.execute('UPDATE rounds SET closed=?,reason=? WHERE id=?',(now(),reason,rid))
            db.execute('UPDATE slots SET token=NULL WHERE round_id=?',(rid,))
            return True
        if op in ('kit','import','note'):
            i=body.get('slot')
            check(type(i) is int and 1<=i<=len(slots),'Choose a valid review slot.')
            slot=slots[i-1]
            binding=dict(meta,slot=i)
            if op=='note':
                check(closed and slot['received'],'Close the round before documenting follow-up.')
                item=body.get('item')
                review=json.loads(slot['assessment'])
                check(type(item) is int and 0<=item<=len(review['objections']),'Unknown objection.')
                kind=body.get('kind')
                check(kind in ('Author response','Verification record','Follow-up evidence'),'Choose a note type.')
                entry=dict(item=item,kind=kind,author=text(body.get('author'),180),note=text(body.get('note')))
                db.execute('INSERT INTO notes VALUES(?,?,?,?)',(rid,i,now(),encode(entry)))
                return True
            check(not closed and not slot['received'],'Invitation closed or already used.')
            if op=='import':
                data=body.get('data')
                check(isinstance(data,dict) and isinstance(data.get('token'),str) and
                      secrets.compare_digest(data['token'].encode(),slot['token'].encode()),'Incorrect invitation.')
                review=validate(data,binding)
                check(all(json.loads(s['assessment'])['reviewer'].casefold()!=review['reviewer'].casefold()
                          for s in slots if s['assessment']),'Reviewer has already contributed.')
                db.execute('UPDATE slots SET token=NULL,received=?,assessment=? WHERE round_id=? AND slot=?',
                           (now(),encode(review),rid,i))
                return True
        def evidence():
            raw=db.execute('SELECT evidence FROM rounds WHERE id=?',(rid,)).fetchone()[0]
            check(digest(raw)==meta['package'],'Pinned evidence has changed.')
            return raw
        if op=='kit':
            invitation=dict(binding,token=slot['token'])
            template=(ROOT/'review_form.html').read_text(encoding='utf-8-sig')
            form=template.replace('__INVITATION__',encode(invitation).replace('<',r'\u003c'))
            return bundle({'review.html':form,'evidence.zip':evidence(),
                           'README.txt':('Private invitation. Open review.html offline. Extract evidence.zip into its own '
                           'folder and inspect README.txt and REVIEW-WORKSHEET.md before running scripts. '
                           'Return only the downloaded assessment JSON privately. Do not forward the invitation. '
                           'Verify this evidence ZIP SHA-256 separately with the coordinator. '+meta['package'])})
        check(op in ('view','archive'),'Unknown operation.')
        result=dict(meta=meta,closed=closed,reason=row['reason'],slots=[],notes=[])
        for s in slots:
            entry=dict(slot=s['slot'],received=s['received'])
            if closed and s['received']:
                entry['assessment']=json.loads(s['assessment'])
            result['slots'].append(entry)
        if closed:
            result['notes']=[dict(json.loads(note),slot=i,created=date) for i,date,note in
                             db.execute('SELECT slot,created,entry FROM notes WHERE round_id=? ORDER BY rowid',(rid,))]
        if op=='view':
            return result
        check(closed,'Close the round before exporting private assessments.')
        return bundle({'round.json':encode(result),'evidence.zip':evidence(),
                       'README.txt':'Private records. No invitation credentials included. Reviewer disclosures and receipts are self-reported. Retain dissent and verify permissions before any use.'})
