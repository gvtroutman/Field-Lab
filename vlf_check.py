"""Independent scalar guided-wave and terminal-voltage check, SI units."""
from functools import lru_cache
import numpy as np
from scipy.special import hankel1, j0
from scipy.linalg import cho_factor, cho_solve
from scipy.spatial.distance import cdist


def field(distance, power, rate, hz=20000):
    """Outgoing cylindrical mode with spherical divergence and RMS normalization."""
    radius = 6371000
    k = 2*np.pi*hz/299792458
    alpha = rate*np.log(10)/20e6
    spreading = np.sqrt(distance/(radius*np.sin(distance/radius)))
    return np.sqrt(120*np.pi*power*k/(4*75000))*hankel1(0,(k+1j*alpha)*distance)*spreading


def grid(n, m, dx, dy):
    return np.array([[(i-(n-1)/2)*dx,(j-(m-1)/2)*dy] for i in range(n) for j in range(m)])


@lru_cache(maxsize=4)
def audit(columns=32, spacing=8000, depth=3500, length=61490, width=84280,
          nx=12, ny=8, rematch=False, loss_scale=1, hz=20000, attenuation_rate=1,
          feed_penalty=None):
    """Rebuild a candidate in SI units without the propagation module."""
    k = 2*np.pi*hz/299792458
    tx = grid(2,columns,depth,spacing)
    rx = grid(nx,ny,length/(nx-1),width/(ny-1))
    radius = 6371000
    lat1, lat2 = tx[:,1]/radius, rx[:,1,None]/radius
    delta = (5e6+rx[:,0,None]-tx[:,0])/radius
    hav = np.sin((lat2-lat1)/2)**2+np.cos(lat1)*np.cos(lat2)*np.sin(delta/2)**2
    distances = 2*radius*np.arcsin(np.sqrt(hav))
    # Integrate the vertical current pattern numerically over elevation.
    z, w = np.polynomial.legendre.leggauss(48)
    # Regular grids repeat the same baselines. Integrate each distinct length once.
    u = k*np.linalg.norm(rx-rx[0],axis=1)
    values = sum(.75*b*(1-a*a)*j0(u*np.sqrt(1-a*a)) for a,b in zip(z,w))
    ix,iy = np.indices((nx,ny)).reshape(2,-1)
    coupling = values[ny*np.abs(ix[:,None]-ix)+np.abs(iy[:,None]-iy)]
    radiation = 40*(k*600)**2
    losses = loss_scale*(.2+1/(2*np.pi*hz*30e-9*1000))
    resistance = radiation*coupling+losses*np.eye(len(rx))
    factor = cho_factor(resistance)
    def match(signal):
        return cho_solve(factor,signal.real)+1j*cho_solve(factor,signal.imag)
    mode = match(np.exp(1j*k*rx[:,0]))
    channel = field(distances,50,attenuation_rate,hz)
    launch = (mode.conj()@channel).conj()
    integral = j0(k*cdist(tx,tx))
    if feed_penalty is not None:
        launch = np.linalg.solve(integral+feed_penalty*np.eye(len(tx)),launch)
    if rematch:
        mode = match(channel@launch)
    def load(error,rate=attenuation_rate):
        angle = np.deg2rad(error)
        tilt = k*np.array([np.cos(angle)-1,np.sin(angle)])
        feeds = launch*np.exp(1j*(tx@tilt))
        feeds /= np.sqrt(np.vdot(feeds,integral@feeds).real)
        transfer = channel if rate==attenuation_rate else field(distances,50,rate,hz)
        voltage = 600*(transfer@feeds)*np.exp(-1j*(rx@tilt))
        return float(.9*.5*abs(np.vdot(mode,voltage))**2/(4*np.vdot(mode,resistance@mode).real))
    # Thomson et al. Table 2, Hawaii to Washington, normalized to 1 kW radiated.
    comparison = [dict(khz=f, observedDb=obs, lwpcDb=lwpc,
                       simpleDb=float(20*np.log10(abs(field(7.8e6,1000,3,f*1000))*1e6)))
                  for f,obs,lwpc in [(19.8,28,28.4),(22.3,26,25.6),(24,23.5,24),(26.1,20.5,20.4)]]
    return dict(alignedW=load(0), offsetW=load(1), quarterDegreeW=load(.25),
                higherLossW=load(0,1.2), comparison=comparison,
                source='https://doi.org/10.1029/2008JA014001')
