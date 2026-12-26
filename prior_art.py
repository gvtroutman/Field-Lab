"""Bounded public metadata searches for qwxrk lab. No study data in queries."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
import gzip
import hashlib
import json
import re
import time
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from literature import TOPICS, retrieve

NASA='NASA Open Data'
SOURCES=('Crossref','OpenAlex','arXiv','Zenodo',NASA)
SKY={'wise','tess','galaxy','roman','red'}
PHRASES=['mesh topology','afterimage adaptation','heat sink fins','rainwater harvesting',
         'truss topology','Helmholtz resonator','network robustness','cellular automata',
         'WISE proper motion','TESS transit','Galaxy Zoo','Roman telescope','infrared extinction']
SEARCH=dict(zip(TOPICS,PHRASES,strict=True))


def now():
    return datetime.now(timezone.utc).isoformat()


def endpoint(source,name):
    q=SEARCH[name]
    if source=='Crossref':
        return 'https://api.crossref.org/works?'+urlencode({'query.title':TOPICS[name][0],'rows':12,'select':'title,DOI,published,abstract,type'})
    if source=='OpenAlex':
        return 'https://api.openalex.org/works?'+urlencode(dict(search=q,per_page=8,select='id,doi,title,publication_year,cited_by_count'))
    if source=='arXiv':
        return 'https://export.arxiv.org/api/query?'+urlencode(dict(search_query='all:"'+q+'"',max_results=8))
    if source=='Zenodo':
        return 'https://zenodo.org/api/records?'+urlencode(dict(q='"'+q+'"',size=8))
    return 'https://data.nasa.gov/data.json'


def download(url,limit):
    req=Request(url,headers={'User-Agent':'qwxrk-lab/1.0 (research metadata)','Accept-Encoding':'gzip'})
    with urlopen(req,timeout=100 if limit>5000000 else 9) as response:
        stream=gzip.GzipFile(fileobj=response) if response.headers.get('Content-Encoding')=='gzip' else response
        body=stream.read(limit+1)
    if len(body)>limit:
        raise ValueError('Response too large')
    return body


def doi(value):
    key=re.sub(r'^https?://(dx\.)?doi\.org/','',str(value).strip().lower())
    return key if re.fullmatch(r'10\.\d+/[^\s]+',key) else ''


def valid_url(url):
    try:
        p=urlsplit(url)
        return p.scheme=='https' and bool(p.hostname) and not p.username and not re.search(r'[\s\\]',url)
    except ValueError:
        return False


def parse(source,body):
    if source=='arXiv':
        root=ET.fromstring(body)
        if root.tag!='{http://www.w3.org/2005/Atom}feed':
            raise ValueError('Unexpected feed')
        for entry in root.findall('{*}entry'):
            url=entry.findtext('{*}id','').replace('http://arxiv.org/','https://arxiv.org/')
            if not url.startswith('https://arxiv.org/abs/'):
                raise ValueError('Invalid arXiv response')
            yield dict(title=entry.findtext('{*}title'),url=url,year=entry.findtext('{*}published','')[:4],doi=entry.findtext('{*}doi'))
    elif source=='OpenAlex':
        for item in json.loads(body)['results']:
            yield dict(title=item['title'],url=item['id'],year=item['publication_year'],doi=item.get('doi'),citations=item.get('cited_by_count'))
    elif source=='Zenodo':
        for item in json.loads(body)['hits']['hits']:
            meta=item['metadata']
            yield dict(title=meta['title'],url='https://zenodo.org/records/'+str(int(item['id'])),
                       year=meta.get('publication_date','')[:4],doi=item.get('doi'),kind=meta.get('resource_type',{}).get('type'))


@lru_cache(maxsize=1)
def nasa():
    body=download(endpoint(NASA,'wise'),160000000)
    matches={name:[] for name in SKY}
    for item in json.loads(body)['dataset']:
        title=item.get('title') or ''
        words=set(re.findall('[a-z]+',title.lower()))
        url=item.get('landingPage') or item.get('identifier') or ''
        if not valid_url(url) or 'icebridge' in words:
            continue
        for name in SKY:
            count=len(words.intersection(TOPICS[name][0].lower().split()))
            anchors={'wise':{'wise','neowise','allwise'},'tess':{'tess'},'roman':{'roman','wfirst'},
                     'red':{'reddening','extinction','infrared'},'galaxy':{'galaxy','galaxies'}}
            if words & anchors[name] and (count>=2 or name in ('wise','tess','roman')):
                matches[name].append((count,dict(title=title,url=url,year=None,doi=item.get('identifier'),kind='dataset')))
    return {n:[p for _,p in sorted(rows,key=lambda x:-x[0])[:8]] for n,rows in matches.items()},hashlib.sha256(body).hexdigest()


def fetch(source,name):
    url=endpoint(source,name)
    if source=='Crossref':
        return dict(retrieve(name),endpoint=url)
    if source==NASA:
        records,checksum=nasa()
        items=records[name]
    else:
        data=download(url,5000000)
        checksum=hashlib.sha256(data).hexdigest()
        items=list(parse(source,data))
    papers=[]
    topic,focus=TOPICS[name]
    for item in items:
        title=' '.join((item['title'] or '').split())[:600]
        if not title or not valid_url(item['url']):
            continue
        words=set(re.findall('[a-z]+',title.lower()))
        item.update(title=title,doi=doi(item.get('doi')),abstract=False,
                    overlap=sorted(words.intersection(topic.lower().split())),
                    terms=sorted(words.intersection(focus.split())))
        papers.append(item)
    return dict(query=topic if source==NASA else SEARCH[name],endpoint=url,retrieved=now(),
                responseSHA256=checksum,papers=papers)


def path_for(folder,source,name):
    return folder/(name+('' if source=='Crossref' else '-'+source.split()[0])+'.json')


def refresh(folder):
    folder.mkdir(exist_ok=True,parents=True)
    def worker(source):
        start=time.monotonic()
        catalog_error=None
        for name in TOPICS:
            if source==NASA and name not in SKY:
                continue
            path=path_for(folder,source,name)
            old=json.loads(path.read_text()) if path.exists() else {}
            if old and time.time()-path.stat().st_mtime<(86400 if old.get('error') else 30*86400):
                continue
            if time.monotonic()-start>260:
                break
            try:
                if catalog_error:
                    raise catalog_error
                result=fetch(source,name)
            except Exception as e:
                if source==NASA:
                    catalog_error=e
                result=dict(old,error=type(e).__name__,attempted=now(),attemptURL=endpoint(source,name))
            tmp=path.with_suffix('.tmp')
            tmp.write_text(json.dumps(result))
            tmp.replace(path)
            print(source,name,result.get('error',len(result.get('papers',[]))),flush=True)
            time.sleep(3.2 if source=='arXiv' else .6)
    with ThreadPoolExecutor(len(SOURCES)) as pool:
        list(pool.map(worker,SOURCES))
    nasa.cache_clear()

CLASSIFICATIONS=('Previously established','Independently rediscovered','Improvement',
                 'Potentially original','Unresolved')


def collect(folder,name,hypothesis):
    from literature import compare
    records={}
    searches=[]
    for source in SOURCES:
        if source==NASA and name not in SKY:
            continue
        path=path_for(folder,source,name)
        entry=json.loads(path.read_text()) if path.exists() else {}
        status='available' if entry.get('retrieved') else 'not searched'
        if entry.get('error'):
            status='cached after error' if entry.get('retrieved') else 'failed'
        elif status=='available' and not entry.get('papers'):
            status='empty'
        meta={k:v for k,v in entry.items() if k!='papers'}
        meta.update(source=source,status=status,count=len(entry.get('papers',[])))
        searches.append(meta)
        for p in entry.get('papers',[]):
            if source==NASA and 'icebridge' in p['title'].lower():
                continue
            key=doi(p.get('doi'))
            url=p.get('url') or ('https://doi.org/'+quote(key,safe='/') if key else '')
            if not valid_url(url):
                continue
            link='https://doi.org/'+quote(key,safe='/') if key else url
            record=records.setdefault(link,dict(p,url=link,doi=key,origins=[]))
            record['origins'].append(dict(source=source,url=url,year=p.get('year'),
                                          title=p['title'],citations=p.get('citations'),kind=p.get('kind')))
    patent='https://patents.google.com/?'+urlencode(dict(q=SEARCH[name]))
    return compare(name,dict(query=TOPICS[name][0],papers=list(records.values()),searches=searches,
                             patentSearch=patent),hypothesis)


def fingerprint(refs):
    return hashlib.sha256(json.dumps(refs,sort_keys=True).encode()).hexdigest()


def bind(folder,review,refs):
    key=fingerprint(refs)
    path=folder/'reviews'/(review['id']+'-'+key+'.json')
    if path.exists():
        decision=json.loads(path.read_text())
        if decision['study']==review['id'] and decision['evidence']==key:
            review.update(novelty=decision['classification'],assessment=decision)
    review['literatureSHA256']=key


def assess(folder,name,classification,reviewer,reason,links):
    study=json.loads((folder/'reports'/'summary.json').read_text())['studies'][name]
    review=study['review']
    refs=study['refs']
    allowed={p['url'] for p in refs['papers']}
    if classification not in CLASSIFICATIONS or not reviewer.strip() or not reason.strip() or not links:
        raise ValueError('Supply a classification, reviewer, rationale and evidence links')
    for link in links:
        if link not in allowed and not re.fullmatch(r'https://patents\.google\.com/patent/[A-Za-z0-9]+(?:/en)?',link):
            raise ValueError('Cite a listed record or a Google Patents publication')
    key=fingerprint(refs)
    if review['literatureSHA256']!=key:
        raise ValueError('Rebuild the research report before reviewing')
    decision=dict(study=review['id'],classification=classification,reviewer=reviewer,reason=reason,
                  citations=links,reviewed=now(),evidence=key)
    dest=folder/'literature'/'reviews'
    dest.mkdir(parents=True,exist_ok=True)
    path=dest/(review['id']+'-'+key+'.json')
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(decision))
    tmp.replace(path)
    return decision


if __name__=='__main__':
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Record a local literature assessment for the latest qwxrk lab report.')
    parser.add_argument('folder',type=Path)
    parser.add_argument('module',choices=TOPICS)
    parser.add_argument('classification',choices=CLASSIFICATIONS)
    parser.add_argument('reviewer')
    parser.add_argument('reason')
    parser.add_argument('citations',nargs='+')
    args=parser.parse_args()
    print(assess(args.folder,args.module,args.classification,args.reviewer,args.reason,args.citations))

