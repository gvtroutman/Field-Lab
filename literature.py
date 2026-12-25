"""Public bibliographic queries. Only fixed topic phrases leave the machine."""
from datetime import datetime, timezone
import json
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Query and methodological assumptions to look for in published metadata.
TOPICS = {
 'shape':('mesh shape descriptors topology genus retrieval','curvature topology invariance'),
 'color':('afterimage cone adaptation color contrast','perception psychophysical adaptation'),
 'thermal':('heat sink fin optimization natural convection','airflow radiation convection'),
 'water':('rainwater harvesting runoff channel collection efficiency','infiltration drainage evaporation'),
 'lattice':('truss topology optimization stiffness compliance','buckling stress displacement'),
 'acoustic':('parallel Helmholtz resonator broadband sound absorption','viscous losses impedance'),
 'network':('network robustness node failures connectivity','cascading connectivity resilience'),
 'emergence':('cellular automata phase transitions activity patterns','entropy complexity criticality'),
 'wise':('WISE brown dwarf proper motion parallax','astrometry parallax motion'),
 'tess':('TESS transit search box least squares','validation false positives'),
 'galaxy':('Galaxy Zoo morphology classification galaxies','bias morphology classification'),
 'roman':('Roman space telescope galaxy morphology imaging','resolution blending photometry'),
 'red':('infrared color selection reddening stars extinction','extinction reddening dust'),
}

# Terms defining how closely the sampled papers address the specific test.
FACETS = {
 'shape':('mesh','topology','genus','descriptor','curvature'),
 'color':('afterimage','cone','chromatic','contrast'),
 'thermal':('fin','spacing','convection','conductance'),
 'water':('runoff','channel','catchment','tilt'),
 'lattice':('truss','bracing','compliance','buckling'),
 'acoustic':('resonator','neck','parallel','helmholtz'),
 'network':('connectivity','failures','robustness','resilience'),
 'emergence':('automata','phase','activity','entropy'),
 'wise':('parallax','motion','astrometry'),
 'tess':('transit','tess','detection','validation'),
 'galaxy':('morphology','classification','zoo','asymmetry'),
 'roman':('roman','morphology','resolution','blending'),
 'red':('extinction','reddening','infrared','dust'),
}


def compare(name,refs,hypothesis):
    """Rerank metadata against the measured feature, without inferring scientific agreement."""
    feature=hypothesis['feature'] if hypothesis else ''
    aliases={'bare':['spacing','fin'],'unbraced':['bracing','truss'],'inward':['routing','channel'],
             'shortColor':['reddening','color'],'corrected':['transit','photometry'],
             'chords':['links','connectivity'],'survival':['automata','rule'],
             'major':['size','morphology'],'axis':['descriptor','shape']}
    keywords=set(aliases.get(feature,[feature.lower()]))-{''}
    for paper in refs['papers']:
        words=set(re.findall('[a-z]+',paper['title'].lower())+paper['overlap']+paper['terms'])
        paper['shared']=sorted(words.intersection(FACETS[name]))
        paper['featureTerms']=sorted(keywords.intersection(words))
        paper['title']=re.sub(r'\[/?ITAL\]','',paper['title'])
    refs['papers'].sort(key=lambda p:('roman' in p['overlap'] if name=='roman' else False,
                                       len(p['featureTerms']),len(p['shared'])),reverse=True)
    if not refs['papers']:return refs
    terms=sorted({word for p in refs['papers'] for word in p['featureTerms']})
    hits=sum(bool(p['featureTerms']) for p in refs['papers'])
    if hypothesis:
        refs['comparison']=f"{hits} of {len(refs['papers'])} metadata records match the feature vocabulary ({', '.join(sorted(keywords))})."
        if not terms:refs['comparison']+=' These papers provide background only.'
    return refs


def retrieve(name):
    topic,focus=TOPICS[name]
    query=urlencode({'query.title':topic,'rows':12,'select':'title,DOI,published,abstract,type'})
    req=Request('https://api.crossref.org/works?'+query,headers={'User-Agent':'FieldLab/0.5 (research metadata)'})
    with urlopen(req,timeout=14) as response:
        items=json.load(response)['message']['items']
    papers={}
    for item in items:
        doi=item.get('DOI','').lower()
        if not re.fullmatch(r'10[.][0-9]+/[^\s]+',doi) or not item.get('title'):continue
        if item.get('type') not in ('journal-article','proceedings-article','book-chapter'):continue
        title=re.sub('<[^>]*>','',item['title'][0])
        words=set(re.findall('[a-z]+',title.lower()+' '+item.get('abstract','').lower()))
        overlap=sorted(set(topic.lower().split()) & words)
        if len(overlap)<2:continue
        terms=sorted(set(focus.split()) & words)
        year=item.get('published',{}).get('date-parts',[[None]])[0][0]
        papers[doi]=dict(doi=doi,title=title,year=year,overlap=overlap,terms=terms,
                         abstract=bool(item.get('abstract')))
    ranked=sorted(papers.values(),key=lambda x:-(len(x['overlap'])+len(x['terms'])))
    return dict(query=topic,papers=ranked[:3],retrieved=datetime.now(timezone.utc).isoformat())


def refresh(folder):
    folder.mkdir(exist_ok=True,parents=True)
    for name in TOPICS:
        path=folder/(name+'.json')
        if path.exists() and time.time()-path.stat().st_mtime<30*86400:continue
        try:
            result=retrieve(name)
            print(name,len(result['papers']),flush=True)
            if result['papers']:
                tmp=path.with_suffix('.tmp')
                tmp.write_text(json.dumps(result))
                tmp.replace(path)
        except Exception as exc:
            print(name,repr(exc),flush=True)
        time.sleep(.6)


if __name__=='__main__':
    from pathlib import Path
    refresh(Path('data/literature'))
