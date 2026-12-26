"""Independent design decoding and sparse reference solvers for qwxrk lab."""
from itertools import combinations
import math

import numpy as np
from scipy.sparse import bmat, coo_matrix, diags
from scipy.sparse.linalg import spsolve


def decode(name, design):
    """Reconstruct the verification inputs without the searcher's rendered view."""
    v = list(map(int, design))
    if name == 'thermal':
        return dict(params=dict(heights=v))
    if name == 'water':
        return dict(view=[v[i:i+13] for i in range(0,130,13)])
    if name == 'acoustic':
        return dict(params=dict(radius=v[:4], depth=v[4:8], neck=v[8:]))
    if name == 'emergence':
        return dict(params=dict(birth=[i for i in range(9) if v[i]],
                                survival=[i for i in range(9) if v[i+9]]))
    if name == 'network':
        edges = [[i,(i+1)%12] for i in range(12)]
        optional = [(a,b) for a,b in combinations(range(12),2) if min(b-a,12-b+a)>1]
    elif name == 'lattice':
        edges = [(i,i+4) for i in range(12)] + [(i,i+1) for i in range(4,16) if i%4!=3]
        optional = sorted((i,i+4+d) for i in range(12) for d in (-1,1) if 0<=i%4+d<4)
    else:
        raise ValueError(name)
    return dict(view=edges+[pair for pair,bit in zip(optional,v,strict=True) if bit])


def fin(heights, h):
    """Graph incidence Laplacian with prescribed base and ambient potentials."""
    sites = {(x,y):i for i,(x,y) in enumerate(
        (x,y) for y in range(max(heights)) for x,height in enumerate(heights) if y<height)}
    if not sites:
        return h
    links = [(i,sites[q]) for (x,y),i in sites.items()
             for q in ((x+1,y),(x,y+1)) if q in sites]
    n = len(sites)
    incidence = coo_matrix((np.tile([1.,-1.],len(links)),
                            (np.repeat(np.arange(len(links)),2),np.asarray(links,dtype=int).ravel())),
                           shape=(len(links),n)).tocsr()
    laplace = incidence.T @ incidence
    base = np.array([float(y==0) for x,y in sites])
    air = 4-laplace.diagonal()-base
    system = laplace+diags(base+h*air)
    temperature = spsolve(system,base)
    loss = h*(air@temperature+heights.count(0))
    gain = base@(1-temperature)+h*heights.count(0)
    if not math.isclose(loss,gain,abs_tol=1e-10,rel_tol=1e-10):
        raise ArithmeticError('Heat balance failure')
    return loss/(12+n)


def truss(edges, site):
    """Mixed force/displacement equations with explicit member flexibility."""
    columns, rows, data, lengths = [], [], [], []
    for member,(a,b) in enumerate(edges):
        dx,dy = b%4-a%4,b//4-a//4
        length = math.hypot(dx,dy)
        lengths.append(length)
        for node,sign in ((a,-1),(b,1)):
            if node<4:
                continue
            for axis,delta in enumerate((dx,dy)):
                rows.append(2*(node-4)+axis)
                columns.append(member)
                data.append(sign*delta/length)
    count = len(edges)
    equilibrium = coo_matrix((data,(rows,columns)),shape=(24,count)).tocsc()
    if np.linalg.matrix_rank(equilibrium.toarray())<24:
        return 0.
    system = bmat([[diags(lengths),-equilibrium.T],[equilibrium,None]],format='csc')
    rhs = np.zeros((count+24,2))
    for j in range(4):
        weight = .25 if site is None else float(site==j)
        rhs[count+16+2*j:count+18+2*j] = weight*np.eye(2)
    solution = spsolve(system,rhs)
    if not np.allclose(system@solution,rhs,rtol=0,atol=1e-10):
        raise ArithmeticError('Truss equilibrium failure')
    return 1/(sum(lengths)*max(np.sum(solution*rhs,axis=0)))
