"""Feedback-driven trials for the lab's original-mechanism models."""
import json
import math
import time
from dataclasses import dataclass

import modern
import approaches

VERSION = 1


@dataclass(frozen=True)
class Experiment:
    parameter: str
    values: range
    scale: int
    start: int
    assumptions: str
    measure: object


def pipeline(n,bore=1.5):
    # Capsules must still traverse the full route in seven days.
    speed=5_000_000/(7*86400)
    loss=.015*(5_000_000/n)/bore*1000*speed**2/2/1e5
    return loss, loss*1.5, loss*1.5/.9**2


def motor(bits,correction=0):
    def residual(degrees):
        return degrees*(1-correction)+(.1 if correction else 0)
    def test(degrees):
        return modern.ripple(bits,residual(degrees))[0]
    return test(.5),test(1),max(test(e) for e in (.5,.75,1,1.25))


def equalizer(resolution):
    # Feedback reads cable tilt and centers the correction between normal and stress.
    def error(tilt,bias,extra):
        desired=tilt+1.5+bias
        boost=round(desired*resolution)/resolution
        return abs(tilt+extra-boost)
    return tuple(max(error(t/10,b,d) for t in range(60,151) for b in biases for d in shifts)
                 for biases,shifts in [([0],[0]),([0],[3]),([-.25,.25],[0,3])])


# Values are ordered by increasing design effort. Conditions and targets stay fixed.
PLANS={
    'Segmented water pipeline':Experiment('Pumped segments',range(1,5001),1,100,
        'Keep 5,000 km and seven days. Test normal flow, 50% extra loss, then both extra loss and 10% capsule slip. Increase water speed to compensate. Start at 1.5 m bore, then narrow the tube to save power with at most one pumped segment per km.',
        pipeline),
    'Hollow platinum filament':Experiment('Outer diameter ratio',range(1000,1901),1000,1900,
        'Keep emitting area and nominal resistance. Test nominal mass, 5% excess metal and 5% excess plus 1% length error. Cap diameter ratio at 1.9 so a 5% thin section stays within twice the original current density.',
        lambda q:(100/q**2,105/q**2,106.05/q**2)),
    'Home Projecting Kinetoscope':Experiment('Gate correction (%)',range(0,1000),10,900,
        'Keep all three film columns. Use 0.5% sensor error, then add 0.2% drift to the stressed reversal. Limit correction to 99.9%.',
        lambda c:(5*(1-c/100)+.5,10*(1-c/100)+.5,10*(1-c/100)+.7)),
    'Blickensderfer Electric':Experiment('Battery capacity (Wh)',range(1,501),1,160,
        'Keep the original motor. Size for the highest assumed draw of 24 W. Retest the stressed shift with 15% battery aging. Limit the pack to 500 Wh.',
        lambda wh:(wh*.85*.90/24,wh*.75*.85/30,wh*.75*.85*.85/30)),
    'Brush wind dynamo':Experiment('Storage efficiency (%)',range(50,100),1,80,
        'Retain one dynamo producing 4 kW for ten hours. Halve wind yield, then include 10% additional distribution loss. Search storage efficiencies through 99%.',
        lambda e:(40*e/100,20*e/100,18*e/100)),
    'Analog Picturephone local loop':Experiment('Equalizer steps per dB',range(1,33),1,1,
        'Preserve analog copper. Center gain between normal and stressed cable tilt, rounding to the nearest step. Test 6 to 15 dB in 0.1 dB steps, then add ±0.25 dB sensing error.',
        equalizer),
    'Tesla’s rotating magnetic field':Experiment('Current resolution (bits)',range(4,17),1,6,
        'Test 0.5° and 1° phase errors, then check ripple across 0.5°, 0.75°, 1° and 1.25°. If 4–16 bits all fail, keep 16 bits and correct a fraction of each phase error, allowing 0.1° residual sensing error.',
        motor),
}


def primary(plan,history):
    """Expand after misses, then bisect the interval between a miss and a pass."""
    if not history:
        return plan.start,'Initial trial'
    tried={r['setting'] for r in history}
    passed=[r['setting'] for r in history if r['passes']]
    if plan.measure in (motor,equalizer):
        # Quantization can make error nonmonotone. Check all cheaper settings too.
        stop=min(passed,default=plan.values.stop)
        return next(((x,'Check discrete settings') for x in plan.values if x<stop and x not in tried),None)
    if not passed:
        last=max(tried)
        if last==plan.values[-1]:
            return None
        step=max(1,last-plan.values[0]+1)
        return min(last+step,plan.values[-1]),'Increase after a miss'
    high=min(passed)
    low=max((x for x in tried if x<high),default=plan.values[0]-1)
    if high-low<=1:
        return None
    return (low+high)//2,'Refine the pass boundary'


def next_value(plan,history):
    initial=[r for r in history if not r.get('followup')]
    choice=primary(plan,initial)
    if choice:
        return (*choice,False)
    extra=[r for r in history if r.get('followup')]
    if plan.measure==motor and not any(r['passes'] for r in initial):
        if not any(r['passes'] for r in extra) and len(extra)<10:
            return (len(extra)+1)*10,'Phase correction (%) at 16 bits',True
    if plan.measure==pipeline and any(r['passes'] for r in initial):
        # At fixed flow speed, hydraulic power scales linearly with bore.
        # Minimize bore subject to pressure, using the full stage allowance.
        lo=max((r['setting'] for r in extra if not r['passes']),default=29)
        hi=min((r['setting'] for r in extra if r['passes']),default=151)
        if hi-lo>1:
            return (lo+hi)//2,'Bore (m) at 5,000 segments',True


def display_value(plan,choice):
    setting,_,extra=choice
    if not extra:
        return setting/plan.scale
    return setting/100 if plan.measure==pipeline else setting


def advance(report,history):
    plan=PLANS[report['name']]
    choice=next_value(plan,history)
    if choice is None:
        return
    setting,reason,extra=choice
    value=display_value(plan,choice)
    if not extra:
        results=plan.measure(value)
    elif plan.measure==motor:
        results=motor(16,value/100)
    else:
        results=pipeline(5000,value)
    target=report['target']
    margins=[target-x if report['condition']=='<=' else x-target for x in results]
    if not all(map(math.isfinite,margins)):
        raise ValueError('Non-finite design trial')
    trial=dict(number=len(history)+1,setting=setting,value=value,reason=reason,followup=extra,
               parameter=reason if extra else plan.parameter,
               normal=results[0],stress=results[1],challenge=results[2],
               passes=min(margins)>=-1e-10,margin=min(margins),created=int(time.time()))
    history.append(trial)
    return trial


def summary(report,history):
    plan=PLANS[report['name']]
    good=[r for r in history if r['passes']]
    best=min(good,key=lambda r:(not r['followup'],r['setting'])) if good else max(history,key=lambda r:r['margin'],default=None)
    choice=next_value(plan,history)
    status=('Refining' if good else 'Searching') if choice else ('Model candidate' if good else 'Range exhausted')
    result=dict(status=status,parameter=plan.parameter,assumptions=plan.assumptions,
                history=history,best=best,next=display_value(plan,choice) if choice else None,
                nextParameter=(choice[1] if choice[2] else plan.parameter) if choice else None)
    if plan.measure==pipeline and best:
        speed=5_000_000/(7*86400*.9)
        bore=best['value'] if best['followup'] else 1.5
        stages=5000 if best['followup'] else best['value']
        flow=math.pi*(bore/2)**2*speed
        power=best['challenge']*1e5*stages*flow/1e9
        result['caveat']=(f'At {bore:g} m bore and {stages:g} segments, hydraulic power alone is about {power:.2f} GW with slip. '
                          'More stages divide pressure loss without reducing total pumping work. '
                          'Power supply, passage through pumps and capsule drag remain unresolved.')
    return result


def key(report):
    if 'requiredEfficiency' in report:
        return json.dumps([VERSION,report['version'],report['name'],report['test']])
    return json.dumps([VERSION,report['version'],report['name'],report['metric'],report['condition'],report['target']])


def iterate(db,originals):
    """Run one cheap trial per distinct model per tick. Commit progress for restart."""
    reports={r['name']:r for r in originals.values()}
    for raw, in db.execute("""SELECT json_extract(lead,'$.modern') FROM pages
            WHERE json_extract(lead,'$.modern.selected') IS NOT NULL
            OR json_extract(lead,'$.modern.requiredEfficiency') IS NOT NULL"""):
        r=json.loads(raw)
        reports[r['name']]=r
    for name,report in reports.items():
        if 'requiredEfficiency' in report:
            approaches.enqueue(db,key(report),report)
            continue
        if name not in PLANS:
            continue
        token=key(report)
        row=db.execute('SELECT history,done FROM iterations WHERE model=?',(token,)).fetchone()
        if row and row[1]:
            history=json.loads(row[0])
            if not any(t['passes'] for t in history):
                approaches.enqueue(db,token,report,summary(report,history))
            continue
        history=json.loads(row[0]) if row else []
        advance(report,history)
        done=next_value(PLANS[name],history) is None
        with db:
            db.execute('INSERT OR REPLACE INTO iterations VALUES(?,?,?)',(token,json.dumps(history),done))
        if done:
            approaches.enqueue(db,token,report,summary(report,history))


def attach(db,report,full=False):
    if 'requiredEfficiency' in report:
        approaches.attach(db,key(report),report,full)
        return
    if report.get('name') not in PLANS or 'selected' not in report:
        return
    row=db.execute('SELECT history FROM iterations WHERE model=?',(key(report),)).fetchone()
    report['iterations']=summary(report,json.loads(row[0]) if row else [])
    approaches.attach(db,key(report),report,full)
