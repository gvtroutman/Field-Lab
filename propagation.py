"""Wardenclyffe path-loss scenarios. No measured station coupling is assumed."""
from functools import lru_cache
import json
from pathlib import Path
from math import ceil, cos, exp, expm1, hypot, log, log10, log1p, pi, sin, sqrt

import numpy as np
import vlf_check

MU = 4e-7 * pi
EPS0 = 8.8541878128e-12
EPS = 10 * EPS0
RADIUS_KM = 6371
FREQUENCIES = (1, 7.83, 76, 1000, 10000)


def shell_paths(distance_km, profile):
    """Split a straight chord at concentric boundaries. Depths are bottom depths."""
    half = RADIUS_KM * sin(distance_km / (2 * RADIUS_KM))
    offset = RADIUS_KM * cos(distance_km / (2 * RADIUS_KM))
    layers = []
    for bottom, sigma in profile:
        inner = sqrt(max(0, (RADIUS_KM - bottom)**2 - offset**2))
        layers.append(dict(bottomKm=bottom, conductivity=sigma, lengthKm=2*(half-inner)))
        if not inner:
            break
        half = inner
    return layers


def layered_paths(distance_km, budget):
    # Synthetic contrasts, not a geological survey of either station.
    results = []
    for name, values in [('Resistive', (1e-5, 1e-4, .001)),
                         ('Conductive', (.01, .001, .1))]:
        layers = shell_paths(distance_km, zip((2, 35, RADIUS_KM), values))
        rows = []
        for hz in FREQUENCIES:
            loss = sum(attenuation(hz, layer['conductivity']) * layer['lengthKm']
                       for layer in layers) * 20000 / log(10)
            rows.append(dict(hz=hz, lossDb=loss, marginDb=budget-loss))
        results.append(dict(name=name, layers=layers, rows=rows))
    return results


def standing_wave(distance_km, required):
    """Single lossy mode with two ports. Rates are relative to internal decay."""
    f0 = 7.83
    overlap = cos(distance_km / RADIUS_KM)**2  # squared P1 vertical field
    # On tune, 4 x² b / (1 + x + bx)² = required, b = receiver overlap.
    denominator = 2 * sqrt(overlap / required) - 1 - overlap
    threshold = 1 / denominator if denominator > 0 else None
    rows = []
    for q in (4, 5, 6):
        for x in (.001, .01, .1, .2, 1):
            y = x * overlap
            for hz in (7, f0, 9):
                detuning = 2*q*(hz-f0)/f0
                fraction = 4*x*y / ((1+x+y)**2 + detuning**2)
                rows.append(dict(hz=hz, internalQ=q, rateRatio=x, efficiency=fraction))
    return dict(hz=f0, overlap=overlap, requiredRateRatio=threshold, rows=rows,
                source='https://www.mdpi.com/2073-4433/7/9/116',
                geometrySource='https://nvlpubs.nist.gov/nistpubs/jres/69D/jresv69Dn8p1043_A1b.pdf#page=8')


def station_sweep(mode, grounds):
    """Refer vertical mode loading to two tuned stations with equal external and loss R."""
    omega = 2*pi*mode['hz']
    # Wheeler multilayer air coil, mean radius, length and winding depth in m.
    radius, length, depth, fill = 2, 2, 1, .5
    henry_per_turn_sq = .8e-6*radius**2 / (.0254*(6*radius+9*length+10*depth))
    rows = []
    for height, top_radius in [(30, 3), (57, 10), (100, 15)]:
        capacitance = 4*pi*EPS0*top_radius
        inductance = 1/(omega**2*capacitance)
        turns = sqrt(inductance/henry_per_turn_sq)
        wire_m = turns*2*pi*radius
        area = fill*length*depth/turns
        copper = 1.72e-8*wire_m/area
        for ground in grounds:
            loss = copper + ground['resistanceOhm']
            for q in (4, 5, 6):
                for gap_km in (50, 75, 100):
                    # RMS energy = epsilon0 E_peak_position² integral(cos² theta dV).
                    volume = 4*pi*(RADIUS_KM*1000)**2*(gap_km*1000)/3
                    modal_r = q*height**2/(omega*EPS0*volume)
                    # Source/load resistance equals series loss at each port.
                    x = modal_r/(2*loss)
                    fraction = on_tune(x, mode['overlap'])
                    ideal_x = modal_r/(2*ground['resistanceOhm'])
                    rows.append(dict(heightM=height, terminalRadiusM=top_radius,
                        capacitanceF=capacitance, inductanceH=inductance, turns=turns,
                        wireKm=wire_m/1000, wireAreaMm2=area*1e6, copperOhm=copper,
                        ground=ground, internalQ=q, gapKm=gap_km, modalOhm=modal_r,
                        rateRatio=x, efficiency=fraction, receivedW=100*.5*fraction*.5,
                        idealCoilRatio=ideal_x, idealCoilW=25*on_tune(ideal_x, mode['overlap'])))
    best = max(rows, key=lambda r:r['receivedW'])
    reference = next(r for r in rows if r['heightM']==57 and r['internalQ']==5
                     and r['gapKm']==75 and r['ground']['radiusM']==5
                     and r['ground']['conductivity']==.01)
    return dict(count=len(rows), best=best, reference=reference,
                bestIdealCoil=max(rows, key=lambda r:r['idealCoilW']),
                coil=dict(radiusM=radius, lengthM=length, depthM=depth, fill=fill),
                byHeight=[max((r for r in rows if r['heightM']==h), key=lambda r:r['receivedW'])
                          for h in sorted({r['heightM'] for r in rows})],
                towerSource='https://teslasciencecenter.org/history/',
                coilSource='https://freecomputerbooks.com/books/Electronics-Wikibooks.pdf#page=149')


def on_tune(x, overlap):
    y = x*overlap
    return 4*x*y/(1+x+y)**2


def terminals():
    """Equivalent hemispherical ground and ideal lumped elevated terminal."""
    rows = [dict(radiusM=a, conductivity=s, resistanceOhm=1/(2*pi*a*s))
            for s in (1e-5, .01) for a in (1, 5, 20)]
    capacitance = 1e-9
    tuning = [dict(hz=f, inductanceH=1/((2*pi*f)**2*capacitance)) for f in (7.83, 76)]
    return dict(grounds=rows, capacitanceF=capacitance, tuning=tuning,
                source='https://www.itu.int/rec/dologin_pub.asp?id=T-REC-K.107-201511-I%21%21PDF-E&lang=e&type=items#page=22',
                patent='https://patents.google.com/patent/US787412A/en')


def attenuation(hz, conductivity):
    """Plane-wave amplitude loss in Np/m for a uniform nonmagnetic medium."""
    omega = 2 * pi * hz
    # Rationalize sqrt(1 + x²) - 1 to retain precision for small conductivity.
    x = conductivity / (omega * EPS)
    return omega * sqrt(MU * EPS / 2) * x / sqrt(hypot(1, x) + 1)


def beam_capture(path_m, wavelength_m, waist_m, receiver_m, jitter_rad):
    """Mean centered Gaussian capture with independent normal angular errors per axis."""
    radius = hypot(waist_m, wavelength_m*path_m/(pi*waist_m))
    # The intensity distribution has per-axis variance w²/4.
    effective = hypot(radius, 2*path_m*jitter_rad)
    return -expm1(-2*(receiver_m/effective)**2)


def receive_resistance(points, wavelength, loss_ratio):
    # Integrate the sin² polar pattern over directions for a horizontal baseline.
    from scipy.spatial.distance import cdist
    u = (2*pi/wavelength)*cdist(points,points)
    np.fill_diagonal(u, 1)
    radiation = 1.5*(np.sin(u)/u + (np.cos(u)-np.sin(u)/u)/u**2)
    np.fill_diagonal(radiation, 1)
    return radiation + loss_ratio*np.eye(len(points))


def grid_resistance(rx, nx, ny, wavelength, loss_ratio):
    """Evaluate the kernel once per distinct displacement on a rectangular grid."""
    u = 2*pi/wavelength*np.linalg.norm(rx-rx[0],axis=1)
    u[0] = 1
    values = 1.5*(np.sin(u)/u + (np.cos(u)-np.sin(u)/u)/u**2)
    values[0] = 1+loss_ratio
    x,y = np.indices((nx,ny),dtype=np.int32).reshape(2,-1)
    return values[ny*np.abs(x[:,None]-x)+np.abs(y[:,None]-y)]


def receive_mode(points, wavelength, loss_ratio):
    """Return matched weights and their dissipated plus radiated power."""
    phase = points*(2*pi/wavelength)
    steering = np.exp(1j*phase[:, 0])
    resistance = receive_resistance(points,wavelength,loss_ratio)
    # Optimize one receive mode with ideal reactive cancellation. Keep its weights
    # fixed for the off-axis check and allow a rematch at the combined port.
    weights = np.linalg.solve(resistance, np.column_stack((steering.real, steering.imag)))
    w = weights[:, 0] + 1j*weights[:, 1]
    gain = np.vdot(steering, w).real
    return w, float(gain)


def array_response(points, wavelength, loss_ratio):
    """Matched array gain relative to one lossless short vertical at the horizon."""
    w, gain = receive_mode(points, wavelength, loss_ratio)
    phase = points*(2*pi/wavelength)
    offset = pi/36
    shifted = np.exp(1j*(phase @ [cos(offset), sin(offset)]))
    stress = abs(np.vdot(w, shifted))**2/(gain + loss_ratio*np.vdot(w,w).real)
    return float(gain), float(stress)


@lru_cache(maxsize=4)
def compact_layouts(height, loss_ratio):
    """Cache dimensionless gains so dashboard refreshes do not repeat the search."""
    designs = []
    for side in (1, 2, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 60, 70):
        for nx, ny in [(2,1),(1,2),(2,2),(3,3),(4,4),(5,5),(6,6),(8,8),
                       (10,10),(5,20),(20,5),(4,25),(25,4),(2,50),(50,2)]:
            pitch = side*1000/(max(nx,ny)-1)
            if pitch < 2*height:
                continue
            points = np.indices((nx,ny)).reshape(2,-1).T*pitch
            gain, stress = array_response(points,299792458/20000,loss_ratio)
            designs.append((nx,ny,pitch,pitch,gain,stress))
    # Search unequal spacing for the lowest-loss element. X follows propagation.
    if height == 600:
        for nx,ny in [(5,20),(8,12),(10,10),(12,8),(16,6),(20,5),(25,4)]:
            grid = np.indices((nx,ny)).reshape(2,-1).T
            for dx in (2,3,4,5,6,6.5,7):
                for dy in (4,6,8,10,11,12,13,14):
                    if max((nx-1)*dx,(ny-1)*dy)>100 or dx==dy:
                        continue
                    gain, stress = array_response(grid*[dx*1000,dy*1000],299792458/20000,loss_ratio)
                    designs.append((nx,ny,dx*1000,dy*1000,gain,stress))
    return tuple(designs)


def compact_receivers(elements, ideal_w, benchmark):
    trials = []
    for e in elements:
        ratio = (e['coilOhm']+e['groundOhm'])/e['radiationOhm']
        for nx,ny,dx,dy,gain,stress in compact_layouts(e['heightM'],ratio):
            length,width = round((nx-1)*dx/1000,8),round((ny-1)*dy/1000,8)
            trials.append(dict(sideKm=max(length,width), nx=nx, ny=ny, lengthKm=length,widthKm=width,
                               heightM=e['heightM'], receivedW=.9*ideal_w*gain,
                               stressW=.9*ideal_w*stress))
    winners = []
    for best in sorted(trials,key=lambda t:(t['sideKm'],-t['receivedW'])):
        if not winners or best['receivedW']>winners[-1]['receivedW']:
            winners.append(best)
    e = max(elements,key=lambda row:row['receivedW'])
    pitch = 299792458/40000
    baseline = np.column_stack((np.zeros(100),np.arange(100)*pitch))
    gain,_ = array_response(baseline,2*pitch,(e['coilOhm']+e['groundOhm'])/e['radiationOhm'])
    return dict(tried=len(trials), winners=winners, benchmarkW=benchmark,
                coupledLineW=.9*ideal_w*gain,
                firstMatch=next((t for t in winners if t['receivedW']>=benchmark),None),
                robust=max(trials,key=lambda t:t['stressW']))


def surface_points(grid, longitude):
    """East/north offsets in km mapped onto a sphere about an equatorial site."""
    x,y = grid.T/RADIUS_KM
    return np.column_stack((np.cos(y)*np.cos(x+longitude),
                            np.cos(y)*np.sin(x+longitude),np.sin(y)))


def launch_norm(feeds, pattern):
    """RMS azimuth response at fixed total power in the guided mode."""
    return sqrt(np.mean(abs(np.einsum('i,ij->j',feeds,pattern))**2))


@lru_cache(maxsize=96)
def launch_grid(columns, spacing, depth, hz=20000):
    wavelength = 299792.458/hz
    tx = np.indices((2,columns)).reshape(2,-1).T*[depth,spacing]
    tx -= tx.mean(axis=0)
    az = np.arange(1024)*2*pi/1024
    directions = np.array([np.cos(az),np.sin(az)])
    return tx, surface_points(tx,0), np.exp(-2j*pi/wavelength*(tx@directions))


@lru_cache(maxsize=8)
def focused_link(distance_km, nx, ny, length, width, loss_ratio, unit_w, target, layouts=None,
                 rematch=False, hz=20000, attenuation_rate=1, feed_penalty=None):
    """Single guided wave, fixed total launch power and two receiving/transmitting sites."""
    wavelength = 299792.458/hz  # km
    k = 2*pi/wavelength
    angle = distance_km/RADIUS_KM
    rx = np.indices((nx,ny)).reshape(2,-1).T*[length/max(1,nx-1),width/max(1,ny-1)]
    rx -= rx.mean(axis=0)
    if rematch:
        from scipy.linalg import cho_factor, cho_solve
        factor = cho_factor(grid_resistance(rx,nx,ny,wavelength,loss_ratio))
        steering = np.exp(1j*k*rx[:,0])
        initial = cho_solve(factor,steering.real)+1j*cho_solve(factor,steering.imag)
        initial_norm = np.vdot(initial,steering).real
    else:
        initial, initial_norm = receive_mode(rx,wavelength,loss_ratio)
    receiver = surface_points(rx,angle)
    rows = []
    if layouts is None:
        layouts = [(n,wavelength/2,wavelength/4) for n in
                   (4,8,12,14,16,18,20,21,22,24,26,27,28,32,36,40,48,56,64,80,96,112,128)]
    for columns,spacing,depth in layouts:
        tx,source,pattern = launch_grid(columns,spacing,depth,hz)
        # Pairwise great-circle distances preserve phase curvature across both sites.
        paths = RADIUS_KM*np.arccos(np.clip(receiver@source.T,-1,1))
        channel = (np.exp(1j*k*(paths-distance_km))*np.sqrt(sin(angle)/np.sin(paths/RADIUS_KM))
                   *10**(-attenuation_rate*(paths-distance_km)/20000))
        # Phase conjugate the complete receiving mode, including aperture curvature.
        response = np.einsum('i,ij->j',initial.conj(),channel)
        focus = response.conj()
        current_ratio = 1.
        if feed_penalty is not None:
            # Penalize large currents in nearly cancelling transmitter modes.
            gram = (pattern @ pattern.conj().T).real/pattern.shape[1]
            reference = np.linalg.norm(focus)/launch_norm(focus,pattern)
            focus = np.linalg.solve(gram+feed_penalty*np.eye(len(tx)),focus)
            current_ratio = float(np.linalg.norm(focus)/launch_norm(focus,pattern)/reference)
        weights, norm = initial, initial_norm
        if rematch:
            # Match the receiver to the actual field once. Freeze it for stress tests.
            signal = np.einsum('ij,j->i',channel,focus)
            weights = cho_solve(factor,signal.real)+1j*cho_solve(factor,signal.imag)
            norm = np.vdot(weights,signal).real
        results = []
        for error,rate in ((0,attenuation_rate), (1,attenuation_rate), (5,attenuation_rate),
                           (0,2), (0,3), (.25,attenuation_rate)):
            tilt = np.array([cos(error*pi/180)-1,sin(error*pi/180)])
            feeds = focus*np.exp(1j*k*(tx@tilt))
            # Normalize the complete azimuth pattern, including sidelobes.
            scale = launch_norm(feeds,pattern)
            path_gain = channel if rate==attenuation_rate else channel*10**(-(rate-attenuation_rate)*paths/20000)
            field = np.einsum('ij,j->i',path_gain,feeds)/scale
            # For the error check shift incident phase relative to fixed receive weights.
            field *= np.exp(-1j*k*(rx@tilt))
            denominator = norm + (loss_ratio*np.vdot(weights,weights).real if error==5 else 0)
            results.append(float(.9*unit_w*abs(np.vdot(weights,field))**2/denominator))
        peak, one, stress, high_loss, day, quarter = results
        rows.append(dict(columns=columns, spanKm=(columns-1)*spacing, depthKm=depth,
                         relativeCurrent=current_ratio,
                         receivedW=peak, oneDegreeW=one, stressW=stress, quarterW=quarter,
                         highLossW=high_loss, dayW=day,
                         minLaunchFraction=.5*target/peak))
    return dict(rows=rows, first=next((r for r in rows if r['receivedW']>=target),None),
                best=max(rows,key=lambda r:r['receivedW']),
                robust=max(rows,key=lambda r:r['oneDegreeW']), depthKm=rows[0]['depthKm'])


@lru_cache(maxsize=4)
def smaller_links(loss_ratio, unit_w, target):
    """Shrink both site envelopes relative to the previous 1-degree winner."""
    reference_span = 39*299792.458/40000
    layouts = tuple((n,spacing,3.5) for spacing in (8,10,12,13)
                    for n in range(10,40) if 100 <= (n-1)*spacing < reference_span)
    trials = []
    for scale in range(50,100,2):
        length,width = 71.5*scale/100,98*scale/100
        for nx,ny in ((12,8),(16,6),(10,9)):
            link = focused_link(5000,nx,ny,length,width,loss_ratio,unit_w,target,layouts)
            for r in link['rows']:
                trials.append(dict(**r,nx=nx,ny=ny,lengthKm=length,widthKm=width,
                                   fraction=max(scale/100,r['spanKm']/reference_span)))
    def choose(error, margin):
        metric = 'oneDegreeW' if error else 'receivedW'
        return min((r for r in trials if min(r[metric],r['receivedW'])>=target*margin),
                   key=lambda r:(r['fraction'],r['spanKm']*r['depthKm']+r['lengthKm']*r['widthKm'],
                                 -r[metric]),default=None)
    return dict(tried=len(trials), aligned=choose(False,1), offset=choose(True,1),
                maxAlignedW=max(r['receivedW'] for r in trials),
                maxOffsetW=max(r['oneDegreeW'] for r in trials),
                margin=choose(True,1.05), maxHighLossW=max(r['highLossW'] for r in trials))


@lru_cache(maxsize=2)
def matched_search(loss_ratio, unit_w, target):
    """Retain the original site limits, allowing more elements inside the receiver."""
    wavelength = 299792.458/20000
    layouts = tuple((n,wavelength/2,wavelength/4) for n in (40,64,80,96,112,128))
    rows = []
    for nx,ny in ((12,8),(16,10),(20,10),(24,12),(32,12),(40,16),(48,16)):
        sites = ((60,70),(70,75),(70,90),(71.5,98)) if nx<=32 else ((71.5,98),)
        for length,width in sites:
            link = focused_link(5000,nx,ny,length,width,loss_ratio,unit_w,target,layouts,True)
            for row in link['rows']:
                rows.append(dict(**row,nx=nx,ny=ny,lengthKm=length,widthKm=width))
    def verify(r):
        audit = vlf_check.audit(r['columns'],wavelength*500,wavelength*250,
                                r['lengthKm']*1000,r['widthKm']*1000,r['nx'],r['ny'],True)
        return dict(**r,checkW=audit['alignedW'],checkOffsetW=audit['offsetW'],
                    quarterDegreeW=audit['quarterDegreeW'],higherLossW=audit['higherLossW'])
    winners = [r for r in rows if r['receivedW']>=target]
    shortlist = []
    for n in sorted({r['columns'] for r in winners}):
        candidates = [r for r in winners if r['columns']==n]
        if candidates:
            shortlist.append(verify(min(candidates,key=lambda r:(r['nx']*r['ny'],
                                                                  r['widthKm']*r['lengthKm']))))
    return dict(tried=len(rows),passed=len(winners),shortlist=shortlist,
                peak=verify(max(rows,key=lambda r:r['receivedW'])),
                bestOffsetW=max(r['oneDegreeW'] for r in rows),
                bestHigherLossW=max(r['highLossW'] for r in rows))


@lru_cache(maxsize=2)
def dense_search(loss_ratio, unit_w, target):
    """Reduce both envelopes relative to the 64-column, 48 x 16 reference."""
    layouts = tuple((n,span/(n-1),3.7) for n,span in
                    ((48,400),(50,410),(52,420),(54,430),(56,440),(56,450),(58,460),(58,470)))
    results = []
    for ny in (16,32,48):
        for length,width in ((62,85),(65,89),(67,92),(69,95),(71,97)):
            link = focused_link(5000,48,ny,length,width,loss_ratio,unit_w,target,layouts,True)
            for r in link['rows']:
                results.append(dict(**r,nx=48,ny=ny,lengthKm=length,widthKm=width,
                        fraction=max(r['spanKm']/(63*299792.458/40000),length/71.5,width/98)))
    def verify(row):
        audit = vlf_check.audit(row['columns'],1000*row['spanKm']/(row['columns']-1),
                                3700,row['lengthKm']*1000,row['widthKm']*1000,48,row['ny'],True)
        return dict(**row,checkW=audit['alignedW'],quarterDegreeW=audit['quarterDegreeW'],
                    higherLossW=audit['higherLossW'])
    passed = [r for r in results if r['receivedW']>=target]
    def pick(rows):
        if rows:
            return verify(min(rows,key=lambda r:(r['fraction'],r['ny'],r['spanKm'],
                                                  r['lengthKm']*r['widthKm'])))
    return dict(tried=len(results), passed=len(passed), smallest=pick(passed),
                reserve=pick([r for r in passed if r['receivedW']>=1.05*target]),
                fewer=pick([r for r in passed if r['ny']<=32]),
                unchangedMaxW=max(r['receivedW'] for r in results if r['ny']==16),
                bestOffsetW=max(r['oneDegreeW'] for r in results))


@lru_cache(maxsize=2)
def tighter_sites(loss_ratio, unit_w, target):
    """Keep the 20 kHz link fixed. Separate geometry changes from loss assumptions."""
    layouts = tuple((54,span/53,3.68) for span in (380,390,400,405,410,415,420,425,428))
    groups = []
    for nx,ny,scale in [(48,48,1),(52,72,1),(52,72,.5)]:
        tested = []
        for length,width in [(62,86),(64,88),(65,90),(66.5,91.5)]:
            if min(length/(nx-1),width/(ny-1)) < 1.2:
                continue
            link = focused_link(5000,nx,ny,length,width,loss_ratio*scale,unit_w,target,layouts,True)
            for r in link['rows']:
                tested.append(dict(**r,lengthKm=length,widthKm=width,
                                   retained=max(length/67,width/92,r['spanKm']/430)))
        passed = [r for r in tested if r['receivedW']>=target]
        def pick(candidates):
            if not candidates:
                return None
            choice = min(candidates,key=lambda r:(r['retained'],r['spanKm'],r['lengthKm']))
            check = vlf_check.audit(54,choice['spanKm']*1000/53,3680,choice['lengthKm']*1000,
                                    choice['widthKm']*1000,nx,ny,True,scale)
            return dict(**choice,checkW=check['alignedW'],quarterDegreeW=check['quarterDegreeW'],
                        higherLossW=check['higherLossW'])
        groups.append(dict(nx=nx,ny=ny,lossScale=scale,tried=len(tested),passed=len(passed),
                           choice=pick(passed),offset=pick([r for r in passed if r['quarterW']>=target]),
                           bestOffsetW=max(r['oneDegreeW'] for r in tested)))
    return groups


def vlf_receivers(night, target_w, distance_km):
    """Illustrative tuned receiving elements along one equal-range arc."""
    wavelength = 299792458/20000
    omega = 2*pi*20000
    pitch = wavelength/2
    circumference = night['wavefrontM2']/75000
    available = 25*10**(-night['lossDb']/10)  # after both conversion factors
    # Use the local RMS field in the guide, not the incident free-space field.
    # Pmatched = (E_local h_eff)^2/(4 R). Rrad = 160 pi² (h_eff/lambda)².
    field_sq = 120*pi*2*available/night['wavefrontM2']
    ideal_w = .5*field_sq*wavelength**2/(640*pi**2)
    rows = []
    for height, nf, q, ground in [(100, 3, 300, 2), (300, 10, 500, 1),
                                  (600, 30, 1000, .2)]:
        # Effective height, not necessarily the mast's physical height.
        reactance = 1/(omega*nf*1e-9)
        coil = reactance/q
        radiation = 160*pi**2*(height/wavelength)**2
        resistance = radiation+ground+coil
        efficiency = radiation/resistance
        aperture = 120*pi*height**2/(4*resistance)
        single = .5*field_sq*height**2/(4*resistance)
        rows.append(dict(heightM=height, capacitanceNf=nf, coilQ=q, groundOhm=ground,
                         inductanceH=reactance/omega, coilOhm=coil, radiationOhm=radiation,
                         matchOhm=resistance, efficiency=efficiency, apertureM2=aperture,
                         receivedW=single, matchedRmsV=sqrt(2*single*resistance)))
    best = max(rows,key=lambda r:r['receivedW'])
    unit = best['receivedW']
    # Treat the entire receiving arc as one station. A passive combiner sums power,
    # not N² times single-element power. Gaussian phase errors reduce coherent output.
    wiring = .9
    coherence = exp(-(pi/6)**2)
    arrays = []
    for count in (1, 4, 14, 100):
        if count*pitch > circumference:
            continue
        local = unit*count
        dc = local*wiring if count>1 else local
        coherent = dc*(coherence+(1-coherence)/count)
        arrays.append(dict(elements=count, spanKm=(count-1)*pitch/1000, localW=local,
                           combinedW=dc, phasedW=coherent, secondsPerJoule=1/(.8*dc)))
    count = ceil(target_w/(unit*wiring))
    compact = compact_receivers(rows,ideal_w,100*unit*wiring)
    top = compact['winners'][-1]
    if distance_km == 5000:
        geometry = Path(__file__).with_name('vlf_geometry.json')
        if target_w == 1 and geometry.is_file():
            compact['staggered'] = json.loads(geometry.read_text(encoding='utf8'))
        refined = Path(__file__).with_name('vlf_refine.json')
        if target_w == 1 and refined.is_file():
            compact['refined'] = json.loads(refined.read_text(encoding='utf8'))
        winding_sites = Path(__file__).with_name('vlf_winding_sites.json')
        if target_w == 1 and winding_sites.is_file():
            compact['shortCoil'] = json.loads(winding_sites.read_text(encoding='utf8'))
        inverse = Path(__file__).with_name('vlf_inverse.json')
        if target_w == 1 and inverse.is_file():
            compact['inverse'] = json.loads(inverse.read_text(encoding='utf8'))
        sweep = Path(__file__).with_name('vlf_sweep.json')
        if target_w == 1 and sweep.is_file():
            compact['frequencyStudy'] = json.loads(sweep.read_text(encoding='utf8'))
        losses = Path(__file__).with_name('vlf_losses.json')
        if target_w == 1 and losses.is_file():
            compact['lossStudy'] = json.loads(losses.read_text(encoding='utf8'))
        reduced = Path(__file__).with_name('vlf_compact.json')
        if target_w == 1 and reduced.is_file():
            compact['windingSites'] = json.loads(reduced.read_text(encoding='utf8'))
        compact['smaller'] = smaller_links((best['groundOhm']+best['coilOhm'])/best['radiationOhm'],
                                           ideal_w,target_w)
        compact['audit'] = vlf_check.audit()
        compact['tighter'] = tighter_sites((best['groundOhm']+best['coilOhm'])/best['radiationOhm'],
                                           ideal_w,target_w)
        compact['dense'] = dense_search((best['groundOhm']+best['coilOhm'])/best['radiationOhm'],
                                        ideal_w,target_w)
        compact['matched'] = matched_search((best['groundOhm']+best['coilOhm'])/best['radiationOhm'],
                                            ideal_w,target_w)
        compact['focused'] = focused_link(distance_km,top['nx'],top['ny'],top['lengthKm'],
            top['widthKm'],(best['groundOhm']+best['coilOhm'])/best['radiationOhm'],
            ideal_w,target_w)
    return dict(elements=rows, arrays=arrays, pitchKm=pitch/1000, availableW=available,
                compact=compact,
                losslessElementW=ideal_w, extrapolatedCount=count,
                ringCapacity=int(circumference/pitch),
                requiredCount=count if count*pitch<=circumference else None,
                requiredSpanKm=(count-1)*pitch/1000 if count*pitch<=circumference else None,
                idealArcKm=circumference*target_w/available/1000 if target_w<=available else None,
                antennaSource='https://www.navy-radio.com/xmtrs/vlf/mrc99-vlf-ADA117419.pdf#page=34',
                apertureSource='https://courses.physics.illinois.edu/phys525/sp2024/units/antennas.pdf#page=14')


def direct_paths(distance_km, required):
    """Single-pass wireless benchmarks with no intermediate hardware."""
    theta = distance_km/RADIUS_KM
    ring = 2*pi*RADIUS_KM*1000*sin(theta)
    chord = 2000*RADIUS_KM*sin(theta/2)
    rows = []
    receivers = None

    def add(name, area, aperture, loss, assumptions):
        capture = min(1, aperture/area)
        surviving = 10**(-loss/10)
        needed = required/surviving
        rows.append(dict(name=name, wavefrontM2=area, apertureM2=aperture,
                         lossDb=loss, capture=capture, receivedW=25*surviving*capture,
                         meetsTarget=surviving*capture>=required, assumptions=assumptions,
                         requiredAreaM2=area*needed if needed<=1 else None))

    # Exclude the antipodal caustic and short paths where a uniform ring is unsuitable.
    if min(distance_km, pi*RADIUS_KM-distance_km) >= 1000:
        for period, rate in [('night', 1), ('day', 3)]:
            add('20 kHz VLF · '+period, ring*75000, (299792458/20000)**2/(4*pi),
                rate*distance_km/1000,
                f'75 km effective layer, {rate} dB per 1,000 km. A unity-gain free-space '
                'aperture is used as a proxy for reception in the waveguide.')
        receivers = vlf_receivers(rows[0],25*required,distance_km)
        add('Atmospheric infrasound', ring*10000, 10000, 0,
            'Continuous 10 km thick acoustic duct, no absorption, leakage or wind disruption.')
        # A = A0 exp(-pi f t / Q), so the dB loss uses 20 log10 of amplitude.
        loss = 20*pi*.05*distance_km/(3.5*200*log(10))
        add('Rayleigh surface waves', ring*35000, 10000, loss,
            '20 s period, 3.5 km/s group speed, Q = 200 and 35 km effective depth.')
    if distance_km >= 10:
        add('Seismic body waves', 2*pi*chord**2, 10000, 0,
            'Uniform hemispherical launch along a straight chord. No attenuation, refraction '
            'or interface losses. Receiver faces the incident wave.')
    return dict(rows=rows, targetW=25*required,
                receivers=receivers,
                minHeightKm=RADIUS_KM*(1/cos(theta/2)-1) if theta<pi else None,
                vlfSource='https://www.spaceacademy.net.au/spacelink/vlf/vlf.htm',
                airSource='https://essd.copernicus.org/articles/14/4201/2022/essd-14-4201-2022.html',
                seismicSource='https://www.mdpi.com/2076-3263/14/2/50')


def terrestrial(distance_km, required):
    """Independent satellite-free budgets. Passive optics never regenerate beam power."""
    target = 25*required
    rows = []
    def add(name, watts, description, **details):
        rows.append(dict(name=name, receivedW=watts, meetsTarget=watts>=target,
                         description=description, **details))

    # Surface Neumann kernel of a homogeneous conducting ball, up to a constant.
    # Expanding in Legendre modes gives sum_{n>=1} (2+1/n) P_n(cos theta).
    if distance_km >= 10:
        def kernel(km):
            t = 2*sin(km/(2*RADIUS_KM))
            return 2/t + log(2/(t+t*t/2))
        spacing = 1  # km between the electrodes at each station
        radius = .005  # km
        mutual = abs(2*kernel(distance_km)-kernel(distance_km-spacing)-kernel(distance_km+spacing))
        ratio = mutual/(2*(kernel(radius)-kernel(spacing)))
        # Load matched to receiver self resistance. Input is accepted DC power.
        add('Galvanic ground current', 100*ratio**2/(4-2*ratio**2),
            'Two aligned electrode pairs, 1 km spacing within each pair and 5 m contact radius. '
            'Uniform conducting sphere at DC, matched receiver, no electrode polarization.',
            transferRatio=ratio)

    fraction = min(1, 10000/(2*pi*distance_km*1000*1000))
    add('Ocean sound channel', 100*.5*.5*fraction,
        'Unbroken ocean route, 1 km thick channel, 10,000 m² effective collector and 50% conversion '
        'at each end. Uniform cylindrical spreading with no absorption or leakage.')

    def chain(name, spans, mirrors, height, waist, aperture, wavelength, jitter, air_db,
              reflection, conversion, description, vertical=0):
        # Equal-height platforms, with optional separate vertical access legs.
        segment = 2*(RADIUS_KM+height)*sin(distance_km/(2*RADIUS_KM*spans))
        clearance = (RADIUS_KM+height)*cos(distance_km/(2*RADIUS_KM*spans))-RADIUS_KM
        if clearance <= 0:
            return
        def capture(km):
            return beam_capture(km*1000, wavelength, waist, aperture, jitter*1e-6)
        collected = capture(segment)**spans * capture(height)**vertical
        before_air = 100*conversion*collected*reflection**mirrors
        # No onboard electrical conversion. Tracking and platform power are external.
        watts = before_air*10**(-air_db/10)
        add(name, watts, description, mirrors=mirrors,
            supportAllowanceW=100*(1-target/watts)/mirrors if mirrors and watts>=target else None,
            spanKm=segment, clearanceM=clearance*1000, captureFraction=collected,
            airLossDb=air_db, airBudgetDb=10*log10(before_air/target) if before_air else None,
            jitterUrad=jitter, reflectivity=reflection, collectorDiameterM=2*aperture,
            waistM=waist, endpointProduct=conversion)

    n = ceil(distance_km/50)
    length = 2*(RADIUS_KM+.1)*sin(distance_km/(2*RADIUS_KM*n))*n
    chain('Tower microwave mirrors', n,n-1,.1,25,60,299792458/5.8e9,1,.005*length,
          .99,.7*.7,'5.8 GHz, 100 m towers, 0.005 dB/km assumed air loss.')
    chain('Tower optical mirrors', n,n-1,.1,.25,1,1.55e-6,1,.02*length,
          .99,.4*.45,'1,550 nm, 100 m towers, 0.02 dB/km assumed air loss.')
    chain('Evacuated optical guide', n,n-1,.1,.25,1,1.55e-6,1,0,
          .99,.4*.45,'Same tower optics inside a continuous evacuated enclosure. '
          'Zero gas loss, no wall clipping. Requires infrastructure along the full route.')
    n = ceil(distance_km/500)
    length = 2*(RADIUS_KM+20)*sin(distance_km/(2*RADIUS_KM*n))*n
    for jitter, rate, label in [(.5,.0005,'Clear'),(2,.0005,'Tracking stress'),(.5,.003,'Haze stress')]:
        chain('Balloon optics · '+label,n,n+1,20,.5,2,1.55e-6,jitter,rate*length-20*log10(.8),
              .99,.4*.45,f'1,550 nm, 20 km altitude, {rate:g} dB/km assumed aloft. '
              'Two vertical links each transmit 80% through the atmosphere.',vertical=2)
    return dict(rows=rows,targetW=target,
                soundSource='https://dosits.org/science/advanced-topics/cylindrical-vs-spherical-spreading/',
                opticsSource='https://www.itu.int/rec/R-REC-P.1814/en')


def alternatives(distance_km, required):
    """Compare independent routes with 100 W available and no added relay energy."""
    angle = distance_km/RADIUS_KM
    rows = []
    def record(name, assumptions, fraction, **details):
        rows.append(dict(name=name, assumptions=assumptions, receivedW=100*fraction,
                         meetsTarget=fraction>=.25*required, **details))

    # Weak coupling between coaxial electrically small loops with reactance cancelled.
    chord_m = 2000*RADIUS_KM*sin(angle/2)
    if chord_m >= 10000:
        a = 100
        resistance = 1.72e-8*2*pi*a/1e-4
        mutual = MU*pi*a**4/(2*chord_m**3)
        u = 2*pi*1*mutual/resistance
        record('Magnetic induction', '1 Hz, two aligned 100 m radius loops, 100 mm² copper. '
               'Ideal tuning in vacuum ignores Earth shielding and tuning losses.',
               (2*u/(4+u*u))**2, mutualH=mutual, loopOhm=resistance)

    # Unfold the specular reflections. This is a spreading benchmark, not an HF forecast.
    def leg_m(height_km, separation):
        return 1000*hypot(height_km, 2*sqrt(RADIUS_KM*(RADIUS_KM+height_km))*sin(separation/2))

    hops = ceil(distance_km/3000)
    path = 2*hops*leg_m(300, angle/(2*hops))
    spread = (100*299792458/1e7/(4*pi*path))**2
    record('HF skywave', f'10 MHz, {hops} hops at 300 km virtual height, 20 dBi at both ends. '
           'Ideal reflections and 50% conversion at each end. Actual ionospheric support varies.',
           .25*spread, pathKm=path/1000)

    altitude = 1500
    visible = (RADIUS_KM+altitude)*cos(angle/2) > RADIUS_KM
    if visible:
        leg = leg_m(altitude, angle/2)
        for name, wavelength, waist, aperture, tx, rx, air, jitter in [
                ('Microwave relay', 299792458/5.8e9, 5, 10, .7, .7, .95, 1e-6),
                ('Optical relay', 1.55e-6, 1, 2, .4, .45, .8, 0),
                ('Optical relay with jitter', 1.55e-6, 1, 2, .4, .45, .8, 1e-6),
                ('Large optical relay', 1.55e-6, 1, 6, .4, .45, .8, 1e-6)]:
            capture = beam_capture(leg,wavelength,waist,aperture,jitter)
            # Receiver converts to electricity and the relay re-emits only that power.
            per_leg = tx*air*capture*rx
            needed = sqrt(.25*required)/(tx*air*rx)
            tolerance = None
            if needed < 1:
                max_radius_sq = -2*aperture**2/log1p(-needed)
                jitter_sq = max_radius_sq - waist**2 - (wavelength*leg/(pi*waist))**2
                if jitter_sq >= 0:
                    tolerance = 1e6*sqrt(jitter_sq)/(2*leg)
            band = '5.8 GHz' if wavelength>.01 else '1,550 nm'
            record(name, f'{band}, {waist} m beam waist radius, {2*aperture} m collectors. '
                   f'Per leg: {tx:.0%} emission, {air:.0%} atmospheric transmission, '
                   f'{rx:.0%} conversion to electricity, {jitter*1e6:g} µrad RMS jitter per axis.',
                   per_leg**2, legKm=leg/1000, capture=capture, legEfficiency=per_leg,
                   relayInputW=100*per_leg, maxJitterUrad=tolerance,
                   overheadBudgetW=100*per_leg-25*required/per_leg if per_leg>=sqrt(.25*required) else None)
    return dict(rows=rows, targetW=25*required, relayVisible=visible, altitudeKm=altitude,
                beamSource='https://www.rp-photonics.com/gaussian_beams.html',
                radioSource='https://www.sws.bom.gov.au/Educational/5/2/2')


def simulate(required, distance_km=5000):
    """Use surface distance for the waveguide and a straight chord for bulk loss."""
    if not 0 < required <= 1 or not 0 < distance_km <= pi * RADIUS_KM:
        raise ValueError('Expected a power fraction and a surface path up to half a circumference')
    budget = -10 * log10(required)
    chord = 2 * RADIUS_KM * sin(distance_km / (2 * RADIUS_KM))
    bulk = []
    for hz in FREQUENCIES:
        for sigma in (1e-5, 1e-3, 0.1):
            alpha = attenuation(hz, sigma)
            # Power decays as exp(-2 alpha d). Stay in dB to avoid underflow.
            loss = 20 * alpha * chord * 1000 / log(10)
            bulk.append(dict(hz=hz, conductivity=sigma, skinDepthKm=.001 / alpha,
                             lossDb=loss, marginDb=budget - loss))
    guide = []
    for period, rate in [('Day', 1.2), ('Night', 0.8)]:
        loss = rate * distance_km / 1000
        guide.append(dict(period=period, dbPer1000Km=rate, lossDb=loss,
                          marginDb=budget - loss, requiredCapture=required * 10**(loss / 10)))
    mode = standing_wave(distance_km, required)
    components = terminals()
    return dict(surfaceKm=distance_km, chordKm=chord, budgetDb=budget, bulk=bulk,
                alternatives=alternatives(distance_km, required),
                direct=direct_paths(distance_km, required),
                terrestrial=terrestrial(distance_km, required),
                layered=layered_paths(distance_km, budget), terminals=components,
                mode=mode, stations=station_sweep(mode, components['grounds']),
                waveguideHz=76, waveguide=guide,
                assumptions='Uniform ground with relative permittivity 10 and relative permeability 1. '
                'Plane-wave absorption only. Omits layering, spreading, electrode geometry and resonances.',
                bulkSource='https://em.geosci.xyz/content/maxwell1_fundamentals/harmonic_planewaves_homogeneous/skindepth.html',
                guideSource='https://pub.igf.edu.pl/files/Pdf/Pubs/134.pdf#page=13')
