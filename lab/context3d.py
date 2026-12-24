"""Area-weighted local surface neighborhoods at three scales, independent of pose."""
import numpy as np
from scipy.spatial.distance import cdist

def context(p,f):
    tri=np.asarray(p,dtype=float)[f]
    weights=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
    weights/=weights.sum()
    cent=tri.mean(1)
    cent-=weights@cent
    cent/=np.sqrt(weights@(cent*cent).sum(1))
    # Stratify samples by cumulative area, not triangle count.
    def sample(n):
        return cent[np.searchsorted(weights.cumsum(),(np.arange(n)+.5)/n)]
    d2=cdist(sample(384),sample(2048),'sqeuclidean')
    return np.concatenate([np.quantile(np.log(np.exp(-d2/(2*s*s)).mean(1)),[.1,.3,.5,.7,.9])
                           for s in (.20,.38,.65)])*.55
