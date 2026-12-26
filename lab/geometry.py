"""Freeform implicit surfaces. Every ranking input is geometric."""
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from scipy import ndimage
from skimage.measure import marching_cubes
import trimesh
from functools import lru_cache
import json,csv,io,base64
HERE=Path(__file__).resolve().parent
SITE=HERE.parent/'gallery'
@lru_cache(3)
def grid(n):
    u=np.linspace(-1.42,1.42,n,dtype=np.float32)
    return np.meshgrid(u,u,u,indexing='ij')
# GP1: reserved 14-digit search seeds. Ordinary historical seeds are unchanged.
def alien_seed(seed):
    return 20690000000000 <= seed < 20960000000000

def wave_gene(rng):
    # A direction, spatial frequency, phase and nonlinear bend are inherited together.
    while True:
        a,b,c=[rng.uniform(-1,1) for _ in range(3)]
        length=(a*a+b*b+c*c)**.5
        if .25<length<=1:break
    scale=rng.uniform(.68,1.28)/length
    return [round(v,5) for v in (a*scale,b*scale,c*scale,rng.uniform(-3.14,3.14),rng.uniform(-.78,.78))]

def polar_library(rng):
    # Six directions around a polar axis, inspired by Saturn's hexagonal jet.
    # Independent phase, bend, pitch and mutations break exact sixfold symmetry.
    xy=[(1,0),(.5,.8660254),(-.5,.8660254),(-1,0),(-.5,-.8660254),(.5,-.8660254)]
    genes=[]
    for a,b in xy:
        scale=rng.uniform(.78,1.17)
        genes.append([round(v,5) for v in (a*scale,b*scale,rng.uniform(-.65,.65),
                      rng.uniform(-3.14,3.14),rng.uniform(-.78,.78))])
    return genes

def alien_fresh(rng,polar=False):
    def tree(depth):
        if not depth:return rng.randrange(6)
        return [rng.randrange(4),tree(depth-1),tree(rng.randrange(depth)),round(rng.uniform(.23,.77),5)]
    shell=[tree(2),round(rng.uniform(.67,.95),5),round(rng.uniform(.34,.64),5),
           round(rng.uniform(-.24,.24),5),rng.randrange(3)]
    return [6,tree(2),round(rng.uniform(1.65,3.15),5),round(rng.uniform(-.5,.5),5),
            round(rng.uniform(.45,.70),5),shell,polar_library(rng) if polar else [wave_gene(rng) for _ in range(6)]]

def alien_fitness(mask,parts,volume,changes):
    # Compare silhouettes, empty columns between occupied runs and mass imbalance.
    views=[mask.any(axis=i) for i in range(3)]
    areas=[int(v.sum()) for v in views]
    spread=max(areas)-min(areas)
    voids=sum(max(0,c//2-a) for c,a in zip(changes,areas))
    silhouette=sum(int(np.count_nonzero(views[i]^views[(i+1)%3])) for i in range(3))
    pos=np.nonzero(mask)
    if not volume:return -10000,(0,0,0,0)
    piece=mask[tuple(slice(int(x.min()),int(x.max())+1) for x in pos)]
    skew=int(np.count_nonzero(piece!=piece[::-1,::-1,::-1]))
    mirror=min(int(np.count_nonzero(piece!=np.flip(piece,i))) for i in range(3))
    # Occupancy against the bounding box discourages solid blobs.
    empty=piece.size-volume
    score=(200*skew//volume+650*mirror//volume+min(silhouette,260)+3*spread+
           6*min(voids,60)+min(empty,500)//4-abs(volume-210)-600*abs(parts-1))
    return score,(mirror*5//volume,voids//10,spread//12,volume//50)

def free_boundary(seed):
    return 20960000000000 <= seed < 20980000000000

def genetic_seed(seed):
    return 20690000000000 <= seed < 21000000000000


# Area of inspiration only. These are geometric fields, not physical models.
def category_coords(X,Y,Z,kind):
    if kind==0:
        # Two diagonal rib fields distort a third family of apertures.
        plus=np.sin(1.65*(X+Y)+.35*Z)
        minus=np.sin(1.65*(X-Y)-.35*Z)
        return X+.24*minus,Y+.24*plus,Z+.48*plus*minus
    if kind==1:
        a=np.sin(X)*np.cos(Y)*np.cos(1.4*Z)
        b=np.sin(Y)*np.cos(Z)*np.cos(1.4*X)
        return X+.47*a,Y-.47*b,Z+.35*((a+b)**2-(a-b)**2)
    if kind==2:
        p=.7071067811865476*(X+Y)
        q=.7071067811865476*(X-Y)
        return X+.26*np.abs(np.sin(2*p)),Y+.26*np.abs(np.sin(2*q)),Z+.32*(np.abs(np.cos(2*X))-np.abs(np.cos(2*Y)))
    if kind==3:
        angle=2.35/(1+.38*(X*X+Y*Y+Z*Z))
        c,s=np.cos(angle),np.sin(angle)
        return c*X-s*Y,s*X+c*Y,Z+.3*angle
    if kind==4:
        def folds(t):return .25*np.sin(t)+.115*np.sin(2*t)+.052*np.sin(4*t)
        return X+folds(Y),Y+folds(Z),Z+folds(X)
    # Modern interpretations. Keep in sync with worker/preview.js.
    if kind==5: # 3:2 harmonics
        return X+.26*np.sin(1.5*Y),Y+.26*np.sin(X),Z+.26*np.cos(1.5*Y-X)
    if kind==6: # Square slope field, 5.5 units of run per 7 of rise
        ridge=np.maximum(np.abs(X),np.abs(Y))+(5.5/7)*Z
        scale=1+.11*np.sin(ridge)
        return X*scale,Y*scale,Z+.31*np.cos(2*ridge)
    if kind==7: # Offset orbital bands around a tilted axis
        u=.8*Y-.6*Z
        v=.6*Y+.8*Z
        band=np.sin(2*np.sqrt(X*X+u*u)-v)
        return X+.23*np.sin(v),Y+.18*band,Z+.24*band
    if kind==8: # Interlocking ridges
        a,b=np.sin(1.6*X),np.sin(1.6*Y)
        return X+.25*b*np.cos(Z),Y-.25*a*np.cos(Z),Z+.38*a*b
    if kind==9: # 4D Projection
        w=.85*np.sin(X+Y-Z)
        u=.8*X-.6*w
        d=16/(16-.6*X-.8*w)
        return u*d,Y*d,Z*d
    if kind==10: # Hyperbolic Geometry
        d=2/(1+np.sqrt(1+.32*(X*X+Y*Y+Z*Z)))
        return X*d,Y*d,Z*d
    if kind==11: # Reaction–Diffusion
        a=.22*np.sin(2*X)*np.cos(2*Y)
        b=.19*np.cos(2*Y)*np.sin(2*Z)
        u=.65+a
        v=.25+b
        r=u*v*v
        du=-.16*8*a-r+.04*(1-u)
        dv=-.08*8*b+r-.1*v
        return X+1.4*du,Y+2*dv,Z+2*(du+dv)
    if kind==12: # Magnetic Fields
        r=X*X+Y*Y+Z*Z+1
        d=.86/(r*r*np.sqrt(r))
        return X+3*X*Z*d,Y+3*Y*Z*d,Z+(3*Z*Z-r)*d
    if kind==13: # Gravity
        a=(X-1)*(X-1)+Y*Y+Z*Z+.55
        b=(X+1)*(X+1)+(Y-.55)*(Y-.55)+Z*Z+.55
        p=.6/(a*np.sqrt(a))
        q=.44/(b*np.sqrt(b))
        return X-(X-1)*p-(X+1)*q,Y-Y*p-(Y-.55)*q,Z-Z*(p+q)
    if kind==14: # Chaos
        a=.5+.5*np.sin(X+Y)
        b=.5+.5*np.sin(Y+Z)
        c=.5+.5*np.sin(Z+X)
        p=4*a*(1-a)
        q=4*b*(1-b)
        h=4*c*(1-c)
        return X+.48*(4*q*(1-q)-.5),Y+.48*(4*h*(1-h)-.5),Z+.48*(4*p*(1-p)-.5)
    if kind==15: # Crystal Growth
        a=np.maximum(np.abs(X+1),np.maximum(np.abs(Y),np.abs(Z)*1.24))
        b=np.maximum(.7071*np.maximum(np.abs(X-1+Y),np.abs(X-1-Y)),np.abs(Z)*.86)
        f=np.minimum(a,b)
        return X+.24*np.sin(2*f),Y+.23*np.cos(2*f),Z+.29*np.sin(a-b)
    if kind==16: # Topology
        r=X*X+Y*Y+Z*Z
        d=1/(r+4)
        a=4*X*d
        b=4*Y*d
        c=4*Z*d
        h=(r-4)*d
        u=a*a-b*b+c*(c*c-3*h*h)
        v=2*a*b+h*(3*c*c-h*h)
        return X+.42*u,Y+.42*v,Z+.29*(u-v)
    if kind==17: # Maya inspiration
        a=np.sin(X+Y)
        b=np.sin((260/365)*(X+Y)+Z)
        return X+.27*b,Y+.27*a,Z+.34*a*b
    if kind==18: # Inca inspiration
        a=np.abs(X+1)+.58*np.abs(Y-.3)+.4*np.abs(Z)
        b=.8*np.abs(X-.7)+np.abs(Y+.5)+.55*np.abs(Z-.2)
        c=np.minimum(a,b)
        return X+.21*np.cos(2*c),Y+.26*np.sin(a-b),Z+.22*np.sin(2*c)
    if kind==19: # Babylonian inspiration
        a=np.sin(1.2*X+Z)
        b=np.cos(1.5*Y-Z)
        return X+.25*b,Y+.22*a,Z+.31*np.sin(a+b+2*Z)
    if kind==20: # Chinese inspiration
        a=np.abs(X+Y)-np.abs(X-Y)
        b=np.abs(Y+Z)-np.abs(Y-Z)
        return X+.22*b,Y+.2*np.sin(a),Z+.19*a
    if kind==21: # Indian inspiration
        a=np.maximum(np.abs(X),np.abs(Y))
        b=np.maximum(np.abs(X+.55),np.abs(Y-.55))
        return X+.24*np.sin(2*b),Y+.25*np.cos(2*a),Z+.25*np.sin(a+2*b+Z)
    if kind==22: # Roman inspiration
        a=np.sqrt(X*X+Z*Z+.04)
        b=np.sqrt(Y*Y+Z*Z+.04)
        return X+.21*np.sin(b),Y+.21*np.sin(a),Z+.33*np.cos(2*np.maximum(a,b))
    if kind==23: # Minoan inspiration
        a=np.sqrt(X*X+Y*Y+.04)
        b=np.sin(3*a+.7*Z)
        return X-.23*b*Y/a,Y+.23*b*X/a,Z+.27*b*np.cos(X+Y)
    if kind==24: # Persian inspiration
        a=X*X+Y*Y+.25
        b=(X*X-Y*Y)/a
        c=2*X*Y/a
        f=b*b*b-3*b*c*c
        return X+.18*f,Y+.24*np.sin(Z+f),Z+.35*f
    raise ValueError('Unknown geometry category')

def category_fresh(rng,seed):
    result=alien_fresh(rng,20940000000000<=seed<20950000000000)
    mode=int(seed)//10000000000
    if 2069<=mode<=2077:
        # Fixed pairs preserve the family across crossover and independent replay.
        pairs=((6,9),(17,14),(18,10),(19,11),(20,15),(21,16),(22,13),(23,12),(24,9))
        result.append(list(pairs[mode-2069]))
    elif mode==2078:
        result.append([rng.randrange(17,25)])
    elif 2079<=mode<=2086:
        result.append([9+mode-2079])
    elif mode==2087:
        # Every variant keeps an ancient transform first, including after crossover.
        kinds=rng.choice(([5],[6],[7],[8],[5,6],[6,5],[5,0],[8,0],[7,6]))
        if rng.randrange(4)==0:result[6]=polar_library(rng)
        result.append(kinds)
    elif mode<2094:
        kinds=rng.sample(range(5),2) if mode==2088 else [2093-mode]
        result.append(kinds)
    return result

def gp_field(x,y,z,s):
    _,tree,k,t,h,bound=s[:6]
    X,Y,Z=k*(x+t*y*z),k*(y-t*x*z),k*(z+t*x*y)
    if s[0]==6:
        if len(s)==8:
            for kind in s[7]:X,Y,Z=category_coords(X,Y,Z,kind)
        atoms=[np.sin(a*X+b*Y+c*Z+phase+bend*np.sin(c*X-a*Y+b*Z)) for a,b,c,phase,bend in s[6]]
    else:
        A,B,C=np.cos(X),np.cos(Y),np.cos(Z)
        D,E,F=np.sin(X),np.sin(Y),np.sin(Z)
        atoms=(.65*(A+B+C),A*B*C-D*E*F,A*B+B*C+C*A+.35,
               D*B+E*C+F*A, D*E+F*.7, A*E-B*D+.6*C)
    def expr(node):
        if isinstance(node,int):return atoms[node]
        op,left,right,w=node
        p,q=expr(left),expr(right)
        if op==0:return (1-w)*p+w*q
        if op==1:return p*q+.18*(p-q)
        if op==2:return p+w*np.sin(3*q)
        return np.sin(p*1.6)-w*q
    v=expr(tree)
    f=v*v-h*h
    if s[0]==6:
        # Interlace two independent sheets. A bent channel follows
        # the evolving wave library through the material.
        u=atoms[0]+.48*atoms[1]-.28*atoms[4]
        b=u*u-(.81*h)**2
        if s[6][0][3]>0:f=.5*(f+b-np.sqrt((f-b)**2+.012))
        cut=2*((.25+.14*t)**2-(x+.23*atoms[3])**2-(z-.21*atoms[5])**2)
        f=.5*(f+cut+np.sqrt((f-cut)**2+.004))
    if isinstance(bound,list):
        # GP2: a second expression evolves the outside of the solid.
        # The quadratic term dominates far from the origin. No clipping to a template.
        shell,scale,depth,lean,axis=bound
        g=x*x+y*y+z*z-scale+depth*np.tanh(expr(shell))+lean*(x,y,z)[axis]
    elif bound==0:g=(x*x)**2+(y*y)**2+(z*z)**2-.64
    elif bound==1:g=(np.sqrt(x*x+y*y)-.67)**2+z*z-.175
    elif bound==2:g=x*x+y*y+z*z+.42*(x*y+y*z+z*x)-.79
    else:g=x*x+y*y+z*z-1.02
    return .5*(f+g+np.sqrt((f-g)**2+.009))

def gp_paths(tree,path=()):
    yield path
    if isinstance(tree,list):
        for j in (1,2):yield from gp_paths(tree[j],path+(j,))

def gp_replace(tree,path,branch):
    if not path:return branch
    out=tree.copy()
    out[path[0]]=gp_replace(tree[path[0]],path[1:],branch)
    return out

@lru_cache(6)
def gp_population(seed):
    # Seven generations per batch. No shared mutable state between searches.
    import random
    rng=random.Random(int(seed))
    alien=alien_seed(seed)
    free=alien or free_boundary(seed)
    def weight():return round(rng.uniform(.23,.77),5)
    def sprout(depth):
        if not depth:return rng.randrange(6)
        return [rng.randrange(4),sprout(depth-1),sprout(rng.randrange(depth)),weight()]
    def boundary():
        return [sprout(rng.randint(1,2)),round(rng.uniform(.58,.98),5),
                round(rng.uniform(.27,.64),5),round(rng.uniform(-.26,.26),5),rng.randrange(3)]
    def fresh():
        if alien:return category_fresh(rng,seed)
        return [5,sprout(rng.randint(1,2)),round(rng.uniform(1.8,3.8),5),
                round(rng.uniform(-.48,.48),5),round(rng.uniform(.36,.65),5),boundary() if free else rng.randrange(4)]
    def breed(mom,dad,cross):
        child=mom.copy()
        tree=mom[1]
        path=rng.choice(list(gp_paths(tree))[1:])
        if cross:
            branch=dad[1]
            for j in rng.choice(list(gp_paths(branch))):branch=branch[j]
            for j in range(2,6):
                if rng.random()<.5:child[j]=dad[j]
        else:
            branch=sprout(rng.randrange(2))
        tree=gp_replace(tree,path,branch)
        if max(map(len,gp_paths(tree)))>3:return fresh()
        if rng.random()<.28:tree=[rng.randrange(4),tree[1],tree[2],weight()]
        child[1]=tree
        j=rng.randrange(3)
        lo,hi,step=[(1.6,4,.32),(-.6,.6,.14),(.28,.72,.08)][j]
        child[2+j]=round(min(hi,max(lo,child[2+j]+rng.uniform(-step,step))),5)
        if free:
            shell=child[5].copy()
            partner=dad if child[5] is mom[5] else mom
            branch=sprout(rng.randrange(2))
            if cross:
                branch=partner[5][0]
                for step in rng.choice(list(gp_paths(branch))):branch=branch[step]
            updated=gp_replace(shell[0],rng.choice(list(gp_paths(shell[0]))[1:]),branch)
            if max(map(len,gp_paths(updated)))<=3:shell[0]=updated
            j=rng.randrange(1,4)
            lo,hi,delta=[(.5,1,.10),(.2,.67,.12),(-.3,.3,.12)][j-1]
            shell[j]=round(min(hi,max(lo,shell[j]+rng.uniform(-delta,delta))),5)
            if rng.random()<.15:shell[4]=rng.randrange(3)
            child[5]=boundary() if rng.random()<.08 else shell
        elif rng.random()<.12:child[5]=rng.randrange(4)
        if alien:
            genes=[g.copy() for g in child[6]]
            if cross:
                for m in range(6):
                    if rng.random()<.4:genes[m]=dad[6][m].copy()
            m=rng.randrange(6)
            if rng.random()<.22:genes[m]=wave_gene(rng)
            else:
                j=rng.randrange(5)
                genes[m][j]=round(max(-3.2,min(3.2,genes[m][j]+rng.uniform(-.25,.25))),5)
            child[6]=genes
            if cross and len(child)==8 and len(child[7])==2 and len(dad[7])==2:
                # Exchange a transformation while keeping two distinct parents.
                inherited=[child[7][0],dad[7][1]]
                if inherited[0]!=inherited[1]:child[7]=inherited
        return child
    axis=np.linspace(-1.28,1.28,13,dtype=np.float64)
    xyz=np.meshgrid(axis,axis,axis,indexing='ij')
    def fitness(s):
        # Prefer one connected region, spatial variety and short expressions.
        mask=gp_field(*xyz,s)<0
        parts=ndimage.label(mask)[1]
        volume=int(mask.sum())
        changes=[int(np.count_nonzero(np.diff(mask,axis=j))) for j in range(3)]
        if alien:return alien_fitness(mask,parts,volume,changes)
        crossings=sum(changes)
        score=min(crossings,660)-abs(volume-260)//2-140*abs(parts-1)
        score-=5*len(list(gp_paths(s[1])))
        if free:
            # Retain different occupancy profiles instead of rewarding a single outline.
            skew=int(np.count_nonzero(mask!=mask[::-1,::-1,::-1]))
            score-=3*len(list(gp_paths(s[5][0])))
            return score,(skew//90,volume//55,crossings//75,min(changes)//32)
        return score,(s[5],volume//55,crossings//75,min(changes)//32)
    pool=[fresh() for _ in range(160)]
    archive={};all_shapes=[]
    for gen in range(7):
        all_shapes.extend(pool)
        if gen==6:break
        for s in pool:
            score,cell=fitness(s)
            if cell not in archive or score>archive[cell][0]:archive[cell]=(score,s)
        ranked=sorted(archive.values(),key=lambda p:-p[0])
        parents=[s for _,s in ranked[:40]]
        if free and len(ranked)>40:
            parents[24:]=[s for _,s in rng.sample(ranked[24:min(120,len(ranked))],16)]
        pool=[fresh() for _ in range(32)]
        for j in range(128):
            pool.append(breed(rng.choice(parents),rng.choice(parents),j<80))
        rng.shuffle(pool)
    return all_shapes

# Separate replay namespace. Never reinterpret a ticket from the original search.
V2_SEED = 20789000000000
V2_LIMIT = V2_SEED + 10**9
FAMILIES = ('Twisted cage', 'Woven rails', 'Interlocking hoops', 'Warped sheets')


def search_parameters(seed, i):
    import random
    rng = random.Random(seed*4096+i)
    family = i % 4
    if family == 3:
        s = alien_fresh(rng, polar=rng.random() < .3)
        return s + [rng.sample(range(25), 2)]
    return [8, family, rng.randint(3, 8), rng.uniform(.11, .185),
            rng.uniform(.46, .74), rng.uniform(.28, .55), rng.uniform(-1.6, 1.6),
            rng.uniform(-np.pi, np.pi), rng.uniform(.04, .17)]


def structure_field(x, y, z, s):
    _, family, count, radius, major, height, twist, phase, amp = s
    def join(a, b):
        return .5*(a+b-np.sqrt((a-b)**2+.00009))
    if family == 0:
        # Two continuous rims joined by helically slanted struts.
        angle = np.arctan2(y,x) - twist*z
        r = np.hypot(x,y)
        radial = r - major - amp*np.cos(3*angle+phase)
        cap = np.abs(z)-height
        web = 2*major/count*np.sin(count*angle/2)
        return radial**2 + join(cap**2, web**2+np.maximum(cap,0)**2) - radius**2
    if family == 1:
        # Two undulating rails, with transverse bridges in a twisted frame.
        t = twist*x
        u = y*np.cos(t)+z*np.sin(t)
        v = z*np.cos(t)-y*np.sin(t)-amp*np.sin(4*x+phase)
        length = major+.15
        span = height+.07*np.sin(3*x+phase)
        rails = (np.abs(u)-span)**2 + np.maximum(np.abs(x)-length,0)**2
        spacing = 2*length/(count-1)
        dx = x-np.clip(np.rint(x/spacing+(count-1)/2),0,count-1)*spacing+length
        bridges = dx**2+np.maximum(abs(u)-span,0)**2
        return v**2+join(rails,bridges)-radius**2
    # Three mutually perpendicular rings, with independently rippled radii.
    def hoop(a,b,c,i):
        theta = np.arctan2(b,a)
        return (np.hypot(a,b)-major-amp*np.sin(count*theta+phase+i))**2 + (c-.18*twist*np.cos(2*theta+i))**2
    return join(join(hoop(x,y,z,0),hoop(y,z,x,1)),hoop(z,x,y,2))-radius**2


def parameters(seed,i):
    if V2_SEED <= seed < V2_LIMIT and 0 <= i < 48:
        return search_parameters(seed,i)
    # Reserved seed band leaves every older ticket reproducible.
    if 20975000000000<=seed<20978000000000 and i<12:
        import random
        r=random.Random(int(seed)*4096+int(i))
        return [7,round(r.random()*6.28,6),r.randrange(2,6),r.randrange(3),
                *[round(r.uniform(a,b),6) for a,b in ((.13,.48),(.105,.29),(.12,.48),(.12,.54),(-3,3),(.0,.53),(.15,.7))]]
    if genetic_seed(seed) and i>=1120:return gp_population(seed)[i-1120]
    if alien_seed(seed):
        import random
        return category_fresh(random.Random(int(seed)*4096+int(i)),seed)
    rng=np.random.default_rng([seed,i,179])
    return [int(rng.integers(4)),int(rng.integers(3,9)),int(rng.integers(1,4)),*rng.uniform(0,1,9).round(6).tolist()]
def field(x,y,z,s):
    if s[0]==8:return structure_field(x,y,z,s)
    if s[0]==7:
        _,phase,n,kind,a,b,c,d,twist,skew,amp=s
        if kind==0:
            t=(x+.95)/1.98
            r=.105+.05*skew
            u=y-c*np.sin(4*t+phase)
            v=z-d*np.sin(6*t-phase)
            core=(np.maximum(abs(x)-.97,0)**2+u*u+v*v)/r**2-1
            ball=((x+.84)/(.23+a*.5))**2+(u/(.27+b))**2+(v/(.24+a*.4))**2-1
            return np.minimum(core,ball)
        r=np.sqrt(x*x+y*y)
        ang=np.arctan2(y,x)
        R=.83+(.04+.13*c)*np.cos(n*ang+phase+twist*z)
        tube=.105+.18*b
        layer=np.abs(z)-(.29+d*.6)
        if kind==2:layer=np.minimum(np.abs(layer),np.abs(z))
        web=2*r*np.abs(np.sin(.5*n*ang+phase+twist*z*.4))/n
        return (r-R)**2+np.minimum(layer*layer,web*web+np.maximum(np.abs(z)-(.29+d*.6),0)**2)-tube*tube
    if s[0] in (5,6):return gp_field(x,y,z,s)
    k,n,m,a,b,c,d,e,f,g,h,j=s
    # Smooth zero sets, with rotational harmonics and a continuous axial twist.
    if k==3:
        u=x*x+y*y+z*z
        l=2.3+a*2.7
        X,Y,Z=np.sin(l*x),np.sin(l*y),np.sin(l*z)
        wave=X*np.cos(l*y)+Y*np.cos(l*z)+Z*np.cos(l*x)
        wave+= (b-.5)*2.1*X*Y*Z+(c-.5)*.9
        outer=u*(.8+.5*d)-.91
        sheet=wave*wave-(.26+.39*e)**2
        return .5*(sheet+outer+np.sqrt((sheet-outer)**2+.055))
    rho=np.sqrt(x*x+y*y+z*z)
    r=np.sqrt(x*x+y*y)
    t=np.arctan2(y,x)
    phase=n*t+(a-.5)*6*z
    blend=r*r/(r*r+.035)
    w=blend*np.cos(phase)
    q=blend*np.sin(phase)
    if k==0:
        # Two warped ribbons sharing a corrugated annulus.
        u=r-.67-(.03+.24*b)*w
        v=z*(.88+.62*c)-(.06+.35*d)*q
        A=(u+(.04+.2*e)*q)**2+(v-.23-.22*f*w)**2
        B=(u-(.04+.2*e)*q)**2+(v+.23+.22*f*w)**2
        return .5*(A+B-np.sqrt((A-B)**2+.0015))-(.12+.132*g)**2
    if k==1:
        # A wave on a radial shell, cut by a second angular mode.
        u=(rho-.71-.15*w-.085*np.sin(4*z))*(1.3+.75*b)
        v=.6*q*np.cos(z*(3+4*c))+.52*np.sin(z*(2.5+4*d)+e*3)+(.1+.33*f)*w
        return u*u+v*v-(.235+.26*g)**2
    # Helical ridges and transverse folds on a closed ring.
    u=r-.63-.125*w
    v=z*(.92+.6*b)-.23*q
    beta=np.arctan2(v,u)
    D=np.sqrt(u*u+v*v)
    mode=np.cos((m+1)*beta-phase)*(.14+.14*c)+.17*np.sin(phase+beta+5*d)
    return D-.305-mode*D/(D+.1)+.095*w*(2*e-1)+.1*(f-.5)
def surface(s,n,draw=None):
    x,y,z=grid(n)
    if draw is not None:
        rot,shift=draw
        pts=np.stack([x.ravel(),y.ravel(),z.ravel()],axis=1)
        x,y,z=((pts+shift)@rot).T.reshape(3,n,n,n)
    v=field(x,y,z,s)
    if any(a.min()<=0 for a in [v[0],v[-1],v[:,0],v[:,-1],v[:,:,0],v[:,:,-1]]) or v.min()>=0:return
    if n<=26 and ndimage.label(v<0)[1]!=1:return
    p,f,_,_=marching_cubes(v,0,allow_degenerate=False,gradient_direction='ascent')
    return p.astype(float)*(2.84/(n-1))-1.42,f.astype(np.int32)
def genus(p,f):
    return int(round(1-(len(p)-len(f)/2)/2))
def descriptor(p,f):
    # Surface integrals and empirical chord lengths are independent of absolute size and pose.
    v=p[f];u=v[:,1]-v[:,0];w=v[:,2]-v[:,0]
    a=np.cross(u,w);area=np.sqrt((a*a).sum(1))*.5
    S=area.sum();vol=abs((a*v[:,0]).sum())/6
    weights=area/S;center=v.mean(1)
    center-=weights@center
    scale=np.sqrt(weights@(center*center).sum(1))
    center/=scale
    evals=np.linalg.eigvalsh((center.T*weights)@center)
    radial=np.linalg.norm(center,axis=1)
    idx=np.argsort(radial)
    rq=np.interp(np.linspace(.05,.95,10),np.cumsum(weights[idx]),radial[idx])
    idx=np.searchsorted(np.cumsum(weights),np.random.default_rng(81).random((2,4096)))
    chords=np.linalg.norm(center[idx[0]]-center[idx[1]],axis=1)
    cq=np.quantile(chords,np.linspace(.05,.95,10))
    # Magnitude of the normal component along the radius describes surface folds.
    normal=np.abs((center*a).sum(1))/(2*area*np.maximum(radial,1.e-7))
    idx=np.argsort(normal)
    nq=np.interp([.1,.3,.5,.7,.9],np.cumsum(weights[idx]),normal[idx])
    return np.r_[np.sqrt(np.maximum(0,evals))*4,rq*1.55,cq*1.25,nq*1.45,
        np.log(S/scale**2)*.85,np.log(max(1.e-6,vol/scale**3))*.75,np.log1p(max(0,genus(p,f)))*.55]
def manifold(p,f):
    m=trimesh.Trimesh(p,f,process=False)
    if m.volume<0:m.invert()
    if not m.is_volume or m.euler_number%2 or m.body_count!=1:return
    if m.euler_number>2 or m.euler_number < -46:return
    return m
def collect(seed,progress=lambda g:None):
    ids=[];features=[]
    for i in range(2240):
        if i%80==0:progress(i//80)
        res=surface(parameters(seed,i),26)
        if res is None:continue
        p,f=res
        if len(f)<500 or not 0<=genus(p,f)<=24:continue
        sig=descriptor(p,f)
        if np.isfinite(sig).all():ids.append(i);features.append(sig)
    return np.array(ids),np.array(features)
from context3d import context
VERSION=2
LEGACY='Form202612190094'
@lru_cache(1)
def corpus():
    data=json.loads((HERE/'comparisons.json').read_text())
    assert len(data)==202 and sum(bool(v['source']) for v in data.values())==128
    return data

def bank(history):
    data=corpus().copy()
    for e in history:
        local=e.get('local')
        if local is None:
            assert e['slug']==LEGACY
            local=context(*surface(e['params'],68)).round(7).tolist()
        data[e['slug']]=dict(handles=e['handles'],sig=e['sig'],local=local,source=None)
    return data

def compare(sig,local,g,refs):
    # Handle count defines a comparison group. It never earns points by itself.
    names=list(refs)
    raw=np.linalg.norm(np.array([v['sig'][:-1] for v in refs.values()])-sig[:-1],axis=1)
    spatial=np.linalg.norm(np.array([v['local'] for v in refs.values()])-local,axis=1)
    combined=np.hypot(raw,spatial)
    rows=[dict(name=k,handles=refs[k]['handles'],globalGap=round(float(a),7),
               localGap=round(float(b),7),distance=round(float(c),7))
          for k,a,b,c in zip(names,raw,spatial,combined)]
    assert np.isfinite(combined).all()
    rows.sort(key=lambda v:(v['distance'],v['name']))
    same=[v for v in rows if v['handles']==g]
    cross=[v for v in rows if v['handles']!=g]
    return dict(same=same,cross=cross)

def distances(report):
    a,b=report['same'],report['cross']
    same=a[0]['distance'] if a else None
    cross=b[0]['distance'] if b else None
    # A nearly identical form with a tiny extra tunnel is still a near duplicate.
    raw=min(v['globalGap'] for v in a+b)
    ok=raw>=.65 and (same if same is not None else cross)>=1.
    gap=min(same,cross+.35) if same is not None and cross is not None else (a or b)[0]['distance']
    return ok,gap

def assess(s,refs,history,coarse):
    a=surface(s,68)
    if not a:return
    g=genus(*a)
    mesh=manifold(*a)
    if mesh is None or len(mesh.faces)>60000:return
    if any(e['params'][:2]==s[:2] and e['handles']==g for e in history):return
    sig=descriptor(*a)
    if np.linalg.norm(sig[:-1]-coarse)>.4:return
    local=context(*a).round(7)
    report=compare(sig,local,g,refs)
    ok,gap=distances(report)
    if not ok:return
    for n in (48,84):
        v=surface(s,n)
        if v is None or genus(*v)!=g or manifold(*v) is None:return
        sig2=descriptor(*v);loc2=context(*v)
        if np.linalg.norm(sig2-sig)>.2 or np.linalg.norm(loc2-local)>.22:return
        if not distances(compare(sig2,loc2,g,refs))[0]:return
    return mesh,g,sig,local,report,gap

def trials(seed,i,s,g,sig,progress,local=None):
    rng=np.random.default_rng([seed,i,818])
    out=io.StringIO()
    w=csv.writer(out,lineterminator='\n')
    w.writerow(['trial','resolution','qx','qy','qz','qw','dx','dy','dz','handles','deviation','pass'])
    hits=0
    for k in range(100):
        if k%10==0:progress(84+k//10)
        n=int(rng.integers(48,61))
        r=Rotation.random(random_state=rng)
        shift=rng.uniform(-.5,.5,3)*2.84/(n-1)
        a=surface(s,n,(r.as_matrix().astype('f'),shift.astype('f')))
        h,dist=-1,99.
        if a and genus(*a)==g and manifold(*a) is not None:
            h=g
            dist=float(np.linalg.norm(descriptor(*a)-sig))
            if local is not None:
                dist=max(dist,float(np.linalg.norm(context(*a)-local))*.20/.22)
            dist=round(dist,7)
        passed=int(h==g and dist<=.20)
        hits+=passed
        w.writerow([k,n,*r.as_quat(),*shift,h,dist,passed])
        if k+1-hits>5:break
    return hits,out.getvalue()

def evaluate(seed,history,progress=lambda g:None):
    ids=[];data=[]
    for b in range(3):
        idx,x=collect(seed+b,lambda g:progress(28*b+g))
        print('BATCH',seed+b,len(idx),flush=True)
        if len(idx):
            ids.extend((seed+b,int(i)) for i in idx)
            data.append(x)
    if len(ids)<1500:return
    refs=bank(history)
    # Coarse bridges are unreliable. Use these 30 features only for shortlisting.
    X=np.vstack(data)[:,:-1]
    sep=cKDTree([v['sig'][:-1] for v in refs.values()]).query(X)[0]
    peer=cKDTree(X).query(X,k=9)[0][:,1:].mean(1)
    scores=np.sqrt(peer*np.minimum(sep,1.8))
    cut=max(.59,float(np.quantile(scores,.995)))
    finalists=[]
    for rank,j in enumerate(np.argsort(-scores),1):
        if scores[j]<cut:break
        if sep[j]<.65 or peer[j]<.28:continue
        batch,i=ids[j];s=parameters(batch,i)
        result=assess(s,refs,history,X[j])
        if result is None:continue
        final=float(np.sqrt(peer[j]*min(result[-1],1.8)))
        if final>=.59:finalists.append((final,rank,j,result))
    print('FINALISTS',len(finalists),flush=True)
    for final,rank,j,result in sorted(finalists,key=lambda row:-row[0]):
        batch,i=ids[j];s=parameters(batch,i)
        mesh,g,sig,local,report,gap=result
        hits,rows=trials(batch,i,s,g,sig,progress,local)
        print('REMESH',batch,i,rank,hits,flush=True)
        if hits<95:continue
        same=report['same']
        e=dict(name='Form',slug='Form'+str(batch),seed=batch,start=seed,index=i,params=s,
            sig=sig.tolist(),handles=g,triangles=len(mesh.faces),hits=hits,rank=rank,
            measured=len(ids),score=float(scores[j]),cut=cut,peer=float(peer[j]),version=VERSION,
            separation=float(sep[j]),gap=gap,nearest=same[0]['name'] if same else None,
            compared=len(refs),local=local.tolist(),final=final)
        record=dict(entry=e,definition='field(x,y,z,params) <= 0 in [-1.42,1.42]^3. Mesh at resolution 68.',
            code='/geometry.py',metric='v2. Same handle count first. Other counts are separate lookalikes. Combined distance uses 30 global and 15 neighborhood features.',
            scores=np.sort(scores).round(7).tolist(),coarse=X[j].tolist(),comparison=report,
            references={k:v['sig'] for k,v in refs.items()})
        return dict(entry=e,frames=record,csv=rows,stl=base64.b64encode(mesh.export(file_type='stl')).decode())

def audit(o,history,repeat=True):
    e=o['entry'];r=o['frames']
    assert r['entry']==e and e['slug']=='Form'+str(e['seed']) and e['seed']-e['start'] in range(3)
    s=parameters(e['seed'],e['index'])
    assert s==e['params'] and 0<=e['index']<2240
    a=surface(s,68);m=manifold(*a)
    assert m is not None and len(m.faces)==e['triangles']<=60000 and genus(*a)==e['handles']
    assert np.allclose(descriptor(*a),e['sig'],atol=1.e-6)
    assert m.export(file_type='stl')==base64.b64decode(o['stl'])
    assert trimesh.load(io.BytesIO(base64.b64decode(o['stl'])),file_type='stl').is_volume
    vals=np.array(r['scores'])
    assert len(vals)==e['measured']>=1500 and np.all(np.diff(vals)>=0)
    assert abs(vals[-e['rank']]-e['score'])<1.e-6 and e['score']>=e['cut']>=.59
    assert abs(max(.59,np.quantile(vals,.995))-e['cut'])<1.e-6
    assert e['peer']>=.28 and e['separation']>=.65 and abs(e['score']**2-e['peer']*min(1.8,e['separation']))<1.e-6
    local=None
    if e['slug']==LEGACY and 'version' not in e:
        assert not history and e['seed']==202612190094 and e['index']==1327
        legacy=dict(zip(json.loads((HERE/'names.json').read_text()),json.loads((HERE/'reference.json').read_text())))
        assert legacy==r['references'] and len(legacy)==e['compared']==74
        gaps={k:float(np.linalg.norm(np.subtract(v[:-1],e['sig'][:-1]))) for k,v in legacy.items()}
        assert abs(min(gaps.values())-e['gap'])<1.e-6 and e['gap']>=1 and min(gaps,key=gaps.get)==e['nearest']
    else:
        refs=bank(history)
        assert e['version']==VERSION and len(refs)==e['compared']
        assert r['references']=={k:v['sig'] for k,v in refs.items()}
        coarse=descriptor(*surface(s,26))[:-1]
        assert np.allclose(coarse,r['coarse'],atol=1.e-6)
        sep=min(np.linalg.norm(coarse-v['sig'][:-1]) for v in refs.values())
        assert abs(e['separation']-sep)<1.e-6
        _,_,_,local,report,gap=assess(s,refs,history,coarse)
        assert np.allclose(local,e['local']) and report==r['comparison']
        assert gap==e['gap'] and (report['same'][0]['name'] if report['same'] else None)==e['nearest']
        assert e['final']>=.59 and abs(e['final']**2-e['peer']*min(gap,1.8))<1.e-6
    assert not any(v['params'][:2]==s[:2] and v['handles']==e['handles'] for v in history)
    tab=np.loadtxt(io.StringIO(o['csv']),delimiter=',',skiprows=1)
    assert tab.shape==(100,12) and np.all(np.isfinite(tab)) and len(np.unique(tab[:,2:9],axis=0))==100
    assert np.array_equal(tab[:,0],np.arange(100)) and np.array_equal(tab[:,-1],(tab[:,-3]==e['handles'])&(tab[:,-2]<=.2))
    assert tab[:,-1].sum()==e['hits']>=95
    if repeat:
        assert trials(e['seed'],e['index'],s,e['handles'],np.array(e['sig']),lambda g:None,local)==(e['hits'],o['csv'])

def check():
    history=[]
    for e in reversed(json.loads((SITE/'forms.json').read_text())):
        stem=SITE/e['slug']
        o=dict(entry=e,frames=json.loads(stem.with_suffix('.json').read_text()),csv=stem.with_suffix('.csv').read_text(),stl=base64.b64encode(stem.with_suffix('.stl').read_bytes()).decode())
        audit(o,history,False)
        history.append(e)
        print(e['slug'],e['hits'])
    assert len(history)==len({v['start'] for v in history})
