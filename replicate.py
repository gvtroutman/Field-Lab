"""Second calculations from captured measurements. No primary scorers imported."""
import itertools
import math
import numpy as np
from scipy import ndimage, stats
from scipy.spatial.distance import cdist


def thermal(r, conductance=.08):
    # Gauss-Seidel site relaxation, then sum losses at exposed surfaces.
    heights=r['params']['heights']
    temp={(x,y):0. for x,h in enumerate(heights) for y in range(1,h+1)}
    adjacent={}
    for x,y in temp:
        adjacent[x,y]=[p for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)) if p in temp]
    for _ in range(3000):
        change=0.
        for p,neighbors in adjacent.items():
            base=int(p[1]==1)
            n=len(neighbors)+base
            value=(sum(temp[q] for q in neighbors)+base)/(n+conductance*(4-n))
            change=max(change,abs(temp[p]-value))
            temp[p]=value
        if change<1e-12:break
    else:
        raise ArithmeticError('Thermal relaxation did not converge')
    loss=sum(t*(4-len(adjacent[p])-(p[1]==1)) for p,t in temp.items())
    return conductance*(loss+heights.count(0))/(12+len(temp))


def water(r, capacity=35):
    # A routing matrix scatters each column's flow into destination channels.
    v=np.zeros(13)
    for row in r['view']:
        a=np.zeros((13,13))
        for j,step in enumerate(row):
            a[max(0,min(12,j+step)),j]=.97 if step else .99
        v=a@np.clip(v+1,0,capacity)
    return sum(v[5:8])/130


def lattice(r, load_site=None):
    # Minimum complementary energy in bar-force space, via SVD.
    rows=[]
    length=0
    for a,b in r['view']:
        d=np.array([a%4-b%4,a//4-b//4])
        size=np.linalg.norm(d)
        length+=size
        row=np.zeros((16,2))
        row[a]=d/size**1.5
        row[b]=-row[a]
        rows.append(row[4:].ravel())
    loads=np.zeros((24,2))
    if load_site is None:
        loads[-8::2,0]=loads[-7::2,1]=.25
    else:
        loads[16+2*load_site,0]=loads[17+2*load_site,1]=1
    forces,_,rank,_=np.linalg.lstsq(np.array(rows).T,loads,rcond=None)
    if rank<24:return 0.
    return 1/(length*max((forces**2).sum(0)))


def acoustic(r, resistance=.5):
    # Real conductance and susceptance, power balance instead of reflection.
    p=r['params']
    absorbed=[]
    for hz in range(200,801,10):
        k=math.tau*hz/343000
        g=b=0.
        for a,d,l in zip(p['radius'],p['depth'],p['neck']):
            x=k*(l+1.7*a)*2500/(math.pi*a*a)-math.cos(k*d)/math.sin(k*d)
            g+=.25*resistance/(resistance**2+x*x)
            b-=.25*x/(resistance**2+x*x)
        absorbed.append(4*g/((1+g)**2+b*b))
    return sum(absorbed)/len(absorbed)


def network(r, outages=2):
    # Connected component counts by depth-first traversal.
    graph=[set() for _ in range(12)]
    pos=[complex(math.cos(i*math.pi/6),math.sin(i*math.pi/6)) for i in range(12)]
    length=0
    for i,j in r['view']:
        graph[i].add(j)
        graph[j].add(i)
        length+=abs(pos[i]-pos[j])
    pairs=0
    for outage in itertools.combinations(range(12),outages):
        left=set(range(12))-set(outage)
        while left:
            stack=[left.pop()]
            n=0
            while stack:
                n+=1
                reached=graph[stack.pop()]&left
                stack.extend(reached)
                left-=reached
            pairs+=n*(n-1)
    return pairs/(math.comb(12,outages)*(12-outages)*(11-outages))-length/100


def emergence(r, grid_seed=42):
    grid=(np.random.default_rng(grid_seed).random((3,20,20))<.3).astype(int)
    kernel=np.ones((1,3,3),int)
    kernel[0,1,1]=0
    scores=[]
    for step in range(48):
        neighbors=ndimage.convolve(grid,kernel,mode='wrap')
        nxt=np.where(grid,np.isin(neighbors,r['params']['survival']),
                     np.isin(neighbors,r['params']['birth'])).astype(int)
        if step>=32:
            changed=abs(nxt-grid).mean((1,2))
            edges=sum(abs(np.diff(nxt,axis=k,append=np.take(nxt,[0],axis=k))).mean((1,2)) for k in [1,2])/2
            scores.extend(np.exp(-40*((changed-.18)**2+(edges-.28)**2)))
        grid=nxt
    return np.mean(scores)


def color(r):
    def cones(code):
        v=[x/255 for x in bytes.fromhex(code[1:])]
        return np.array([[.314,.640,.046],[.155,.758,.087],[.018,.109,.873]])@[
            x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in v]
    def chroma(v):
        l,m,s=v
        return np.array([4*(l-m),s-(l+m)/2])/(.15+sum(v))
    a,b=cones(r['a']),cones(r['b'])
    before=chroma(b)
    after=chroma(b/(.5+2*a))
    return (after-before)@before/math.sqrt(np.linalg.norm(before))


def shape(r):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    f=np.array(r['faces'])
    edges=np.sort(np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1)
    unique,counts=np.unique(edges,axis=0,return_counts=True)
    if not np.all(counts==2):raise ValueError('Open or non-manifold edges')
    n=r['vertices']
    graph=coo_matrix((np.ones(len(unique)),unique.T),shape=(n,n))
    return connected_components(graph,directed=False,return_labels=False)-(n-len(unique)+len(f))/2


def wise(r):
    years=(np.array(r['mjd'])-r['mjd'][0])/365.25
    return math.hypot(*(stats.theilslopes(axis,years).slope for axis in np.array(r['points']).T))


def tess(r):
    return np.median(r['rawDepths'])


def galaxy(r):
    return r['featureCount']/r['responseCount']


def roman(r):
    return float(cdist([r['xy']],r['neighbors']).argmin()==r['matched'])


def red(r):
    a,b,c,d=r['flux']
    return np.array([2.5*math.log10(b/a),2.5*math.log10(d/c)])


METHODS={
 'shape':(shape,'Mesh handles from explicit edge incidence and connected components',0),
 'color':(color,'Scalar cone response and projected vector difference',1e-8),
 'thermal':(thermal,'Iterative energy balance and exposed-face heat loss',1e-8),
 'water':(water,'Channel routing matrix',1e-8),
 'lattice':(lattice,'Equilibrium in bar-force space using singular values',1e-8),
 'acoustic':(acoustic,'Real-valued power balance across 61 frequencies',1e-8),
 'network':(network,'Depth-first component traversal across 66 outages',1e-8),
 'emergence':(emergence,'Wrapped convolution and finite differences',1e-8),
 'wise':(wise,'Theil–Sen motion versus least squares, arcsec/year',.25),
 'tess':(tess,'Median raw versus corrected event depth, ppm (same event windows)',None),
 'galaxy':(galaxy,'Recount feature votes from published response totals',.0011),
 'roman':(roman,'Brute-force nearest source in the paired band, 1 means same label',0),
 'red':(red,'Direct flux ratios for both color indices, mag',1e-7)
}


def check(name,r):
    fn,method,tol=METHODS[name]
    expected=r.get('expected',r.get('score'))
    if name=='tess':tol=max(50,.25*abs(expected))
    result=np.asarray(fn(r),float)
    error=float(np.max(abs(result-expected)))
    return dict(method=method,expected=expected,computed=result.tolist(),error=error,
                tolerance=tol,agrees=error<=tol)



def interval(values,seed=214):
    """Percentile resampling of independent units or whole observation blocks."""
    a=np.asarray(values,float)
    if len(a)<2:return None
    draws=np.random.default_rng(seed).choice(a,(2000,len(a)),replace=True).mean(1)
    return np.percentile(draws,[2.5,97.5]).tolist()


def contrast(groups,col,threshold):
    # Cluster bootstrap keeps all measurements from the same job or subject together.
    block=[]
    for group in groups:
        a=np.asarray(group,float)
        mask=a[:,col]>threshold
        block.append([a[mask,-1].sum(),mask.sum(),a[~mask,-1].sum(),(~mask).sum()])
    sums=np.asarray(block).sum(0)
    if min(sums[1],sums[3])<2:return None
    resampled=np.random.default_rng(817).choice(len(block),(1500,len(block)))
    a,n,b,m=np.asarray(block)[resampled].sum(1).T
    ok=(n>0)&(m>0)
    ci=None
    if ok.sum()>1200 and len(block)>=5:
        ci=np.percentile(a[ok]/n[ok]-b[ok]/m[ok],[2.5,97.5]).tolist()
    return dict(high=sums[0]/sums[1],low=sums[2]/sums[3],counts=[int(sums[1]),int(sums[3])],
                delta=sums[0]/sums[1]-sums[2]/sums[3],interval=ci,blocks=len(block))


def hypothesize(study):
    groups=[g for g in study['groups'] if g]
    if len(groups)<8:return None
    cut=len(groups)*2//3
    a=np.vstack(groups[:cut])
    candidates=[]
    for col in range(a.shape[1]-1):
        x=a[:,col]
        if np.ptp(x)==0 or np.ptp(a[:,-1])==0:continue
        threshold=float(np.median(x))
        if threshold==x.max():threshold=float(np.unique(x)[-2])
        c=contrast(groups[:cut],col,threshold)
        if c and min(c['counts'])>=max(3,len(a)*.1):
            candidates.append((abs(c['delta']),col,threshold,c))
    if not candidates:return None
    _,col,threshold,train=max(candidates)
    test=contrast(groups[cut:],col,threshold)
    direction=1 if train['delta']>0 else -1
    relation='higher' if direction>0 else 'lower'
    feature=study['features'][col]
    labels={'gap':'observation gap in years' if 'arcsec' in study['target'] else 'coarse mesh gap',
            'radius':'mean neck radius in mm','axis':'first principal spread',
            'unbraced':'number of unbraced cells','bare':'fraction of bare columns',
            'survival':'number of survival rules','inward':'average inward routing',
            'corrected':'corrected event depth in ppm','major':'primary semimajor axis in arcsec',
            'shortColor':'F062 minus F087 in magnitudes','chords':'number of extra links',
            'green':'normalized green level','asymmetry':'image asymmetry'}
    target=study['target']
    target=target[0].lower()+target[1:] if not target.startswith('F106') else target
    question=f"Is {target} {relation} when the {labels.get(feature,feature)} exceeds {threshold:.5g}?"
    return dict(feature=feature,column=col,threshold=threshold,question=question,
                train=train,test=test,direction=direction,verdict=verdict(test,direction))


def verdict(test,direction):
    if not test or not test['interval']:return 'Insufficient evidence'
    lo,hi=sorted(direction*x for x in test['interval'])
    if lo>0:return 'Direction repeated'
    if hi<0:return 'Direction reversed'
    return 'Inconclusive'


def transfer(data):
    """Learn a direction from networks, then test a paired truss comparison."""
    batches=data['source']
    gaps=[]
    for pair in batches:
        low,high=pair
        gaps.append(network(high)-network(low))
    sign=1 if np.mean(gaps)>0 else -1
    paired=[]
    for low,high in data['target']:
        paired.append(lattice(high)-lattice(low))
    return dict(source=float(np.mean(gaps)),sourceCI=interval(gaps),target=float(np.mean(paired)),
                targetCI=interval(paired),n=len(paired),direction=sign,
                verdict=verdict(dict(interval=interval(paired)),sign) if min(sign*x for x in interval(gaps))>0 else 'Source inconclusive')


def challenge(study, h):
    """Test the locked direction on separate simulation batches."""
    gaps = []
    missing = []
    for i, group in enumerate(study.get('followup', [])):
        result = contrast([group], h['column'], h['threshold'])
        if result is None:
            missing.append(i)
        else:
            gaps.append((i, float(result['delta']) * h['direction']))
    values = [x for _, x in gaps]
    wins = sum(x > 0 for x in values)
    n = len(values)
    # Ties count against support. Under the null P(positive) <= 1/2.
    p = float(stats.binomtest(wins, n, alternative='greater').pvalue) if n else None
    return dict(batchEffects=gaps, excluded=missing, positive=wins,
                reversals=[i for i, x in gaps if x < 0], p=p,
                mean=float(np.mean(values)) if n else None, meanCI95=interval(values),
                predictionRange=[min(values), max(values)] if n >= 2 else None,
                coverage=(n-1)/(n+1) if n >= 2 else None)


def holm(tests):
    """Control familywise error across this report's fresh comparisons."""
    previous = 0.
    for i, test in enumerate(sorted(tests, key=lambda t: t['p'] if t['p'] is not None else 1)):
        test['familySize'] = len(tests)
        test['adjustedP'] = None
        if test['p'] is not None:
            previous = max(previous, min(1., (len(tests)-i)*test['p']))
            test['adjustedP'] = previous


def analyze(inputs):
    results={}
    for name,study in inputs['studies'].items():
        checks=[]
        for row in study['cases']:
            try:checks.append(check(name,row))
            except (ValueError,IndexError,ArithmeticError) as e:checks.append(dict(agrees=False,reason=str(e)))
        h=hypothesize(study)
        if h and study.get('followup'):
            fresh=contrast(study['followup'],h['column'],h['threshold'])
            h.update(fresh=fresh,freshVerdict=verdict(fresh,h['direction']),
                     challenge=challenge(study,h))
        results[name]=dict(checks=checks,hypothesis=h)
    holm([v['hypothesis']['challenge'] for v in results.values()
          if 'challenge' in (v['hypothesis'] or {})])
    return dict(results=results,transfer=transfer(inputs['transfer']))


if __name__=='__main__':
    import json
    from pathlib import Path
    directory=Path(__file__).parent
    data=json.loads((directory/'inputs.json').read_text())
    result=analyze(data)
    (directory/'replayed.json').write_text(json.dumps(result,allow_nan=False,indent=2))
    print('Replayed',len(result['results']),'studies. Compare replayed.json with results.json.')
