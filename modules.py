"""Deterministic research adapters. One job ID maps to one fixed range."""
import sys,json
from pathlib import Path
from functools import lru_cache
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'lab'))
import geometry as geo
import learning

@lru_cache(None)
def palette(n):
    i=np.arange(n**3)
    rgb=np.floor(np.stack([i//(n*n),i//n%n,i%n],1)*255/(n-1)+.5)
    r,g,b=np.where(rgb<=10,rgb/3294.6,((rgb/255+.055)/1.055)**2.4).T
    l=.314*r+.640*g+.046*b
    m=.155*r+.758*g+.087*b
    s=.018*r+.109*g+.873*b
    x,y=xy(l,m,s)
    c=np.hypot(x,y)
    bins=(np.floor((np.arctan2(y,x)+np.pi)*6/np.pi)%12).astype(int)
    return rgb.astype(int),(l,m,s),x,y,c,[np.where((bins==j)&(c>=.12))[0] for j in range(12)]

def xy(l,m,s):
    d=.15+l+m+s
    return 4*(l-m)/d,(s-(l+m)/2)/d

def colors(job,n=33,*,samples=None,policy=None):
    rgb,cones,x,y,c,groups=palette(n)
    start=job*64
    end=min(start+64,len(c))
    top={}
    def code(i):return '#%02x%02x%02x'%tuple(rgb[i])
    for a in range(start,end,8):
        u,v=xy(*(z[None,:]*.5/(.25+z[a:min(a+8,end),None]) for z in cones))
        score=((u*x+v*y)/np.maximum(1e-15,c)-c)*np.sqrt(c)
        if samples is not None:
            peaks=np.maximum(0,score[:,c>=.12].max(axis=1))
            for offset,peak in enumerate(peaks):
                samples.append([*(rgb[a+offset]/255.).tolist(),float(peak)])
        for j,ids in enumerate(groups):
            if not len(ids):continue
            subset=score[:,ids]
            i,k=np.unravel_index(subset.argmax(),subset.shape)
            val=float(subset[i,k])
            if val>top.get(j,{}).get('score',0):
                top[j]=dict(bin=j,a=code(a+i),b=code(ids[k]),score=val)
    return (end-start)*len(c),list(top.values())

@lru_cache(None)
def catalog():
    history=json.loads((ROOT/'lab/forms.json').read_text())
    refs=geo.bank(history)
    return history,refs,np.array([r['sig'][:-1] for r in refs.values()])

@lru_cache(None)
def expanded_catalog():
    history, original, _ = catalog()
    refs = original.copy()
    for size, file in [(64,'references.json'),(84,'references84.json'),(84,'structures.json')]:
        for label, row in json.loads((ROOT/'audit'/file).read_text()).items():
            refs[f'{label} [{size}]'] = row
    return history, refs, np.array([r['sig'][:-1] for r in refs.values()])


def stable_shape(seed, index, params, genus, sig, local):
    rng=np.random.default_rng([seed,index,765])
    for n in (72,88,112):
        rot=geo.Rotation.random(random_state=rng).as_matrix().astype('f')
        shift=(rng.uniform(-.5,.5,3)*2.84/(n-1)).astype('f')
        mesh=geo.surface(params,n,(rot,shift))
        if not mesh or geo.genus(*mesh)!=genus or geo.manifold(*mesh) is None:return False
        if np.linalg.norm(geo.descriptor(*mesh)-sig)>.20:return False
        if np.linalg.norm(geo.context(*mesh)-local)>.22:return False
    return True


def shapes(job,*,samples=None,policy=None,tally=None,legacy=False):
    history,refs,bank=catalog() if legacy else expanded_catalog()
    seed=(20700000000000 if legacy else geo.V2_SEED)+job
    pool=[]
    for i in range(48):
        s=geo.parameters(seed,i)
        mesh=geo.surface(s,26)
        if mesh is None or len(mesh[1])<500 or not 0<=geo.genus(*mesh)<=24: continue
        sig=geo.descriptor(*mesh)[:-1]
        if np.isfinite(sig).all():
            pool.append((float(np.linalg.norm(bank-sig,axis=1).min()),i,s,sig))
    results=[]
    if not pool:
        return 48,results
    features=[[gap,*sig[[0,7,25,28]].tolist()] for gap,_,_,sig in pool]
    # The plain rule sends the four largest gaps. A comparison job checks both rules' picks.
    mode=(policy or {}).get('mode','plain')
    picks={'plain':[int(k) for k in learning.select_shapes(None,features,job)]}
    if mode!='plain':picks['learned']=[int(k) for k in learning.select_shapes(policy,features,job)]
    if not legacy:
        # Reserve one slot per viable construction, then fill from the policy.
        for method, order in picks.items():
            ranked=order+sorted(set(range(len(pool)))-set(order),key=lambda k:(-pool[k][0],k))
            first={}
            for k in ranked:first.setdefault(pool[k][1]%4,k)
            picks[method]=list(dict.fromkeys([*first.values(),*order]))[:4]
    chosen=picks['learned'] if mode=='learned' else list(dict.fromkeys(sum(picks.values(),[])))
    good=set()
    for k in chosen:
        _,i,s,coarse=pool[k]
        if samples is not None:
            samples.append([*features[k],0.])
        mesh=geo.surface(s,68)
        if mesh is None or geo.manifold(*mesh) is None:continue
        sig=geo.descriptor(*mesh)
        g=geo.genus(*mesh)
        local=geo.context(*mesh).round(7)
        report=geo.compare(sig,local,g,refs)
        near=min(report['same']+report['cross'],key=lambda r:r['distance'])
        ok,gap=geo.distances(report)
        if samples is not None:
            samples[-1][-1]=float(gap)
        passed=ok and geo.assess(s,refs,history,coarse) is not None
        if passed and not legacy:
            passed=stable_shape(seed,i,s,g,sig,local)
        if passed:good.add(k)
        results.append(dict(seed=seed,index=i,score=gap,handles=g,nearest=near['name'],
                      distance=near['distance'],passed=passed,sig=sig.tolist()))
        if not legacy:
            results[-1].update(version=2,family=geo.FAMILIES[i%4])
    if tally is not None and mode=='both':
        tally.update({name:len(good.intersection(ks)) for name,ks in picks.items()})
    return 48,results

def model(seed,index):
    return geo.manifold(*geo.surface(geo.parameters(seed,index),68))

@lru_cache(32)
def preview(seed,index):
    return render_preview(model(seed,index))

def render_preview(mesh):
    from PIL import Image,ImageDraw
    import io
    t=mesh.triangles@geo.Rotation.from_euler('xy',[.48,.65]).as_matrix()
    t-=t.mean((0,1))
    t*=205/abs(t[:,:,:2]).max()
    t+=np.array([240,240,0])
    img=Image.new('RGB',(480,480),'#172425')
    pen=ImageDraw.Draw(img)
    normals=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    normals/=np.linalg.norm(normals,axis=1)[:,None]
    light=np.clip(normals@[-.4,-.7,.57],0,1)
    for i in t[:,:,2].mean(1).argsort():
        if normals[i,2]>0:
            pen.polygon(t[i,:,:2].flatten().tolist(),tuple(int(v) for v in [45+180*light[i],90+165*light[i],85+150*light[i]]))
    out=io.BytesIO()
    img.resize((240,240)).save(out,'PNG')
    return out.getvalue()
MODULES={'shape':(shapes,None),'color':(colors,(33**3+63)//64)}
import experiments
MODULES.update(experiments.MODULES)
