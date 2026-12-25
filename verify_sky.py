"""Offline checks for the first cached public-data batch. Run with the sky interpreter."""
import json
from pathlib import Path
from unittest.mock import patch
import citizen as c
import sky_learning
from observatory import Observatory

def verify():
    with patch('requests.get',side_effect=AssertionError('Unexpected network access')):
        for name,search in c.SEARCHES.items():
            actual=search(0)
            saved=json.loads((c.ROOT/f'{name}-0.json').read_text())
            assert actual['count']==saved['count']
            assert actual['rows'] and actual['rows']==saved['rows']
            for row in actual['rows']:
                assert -90<=row['dec']<=90 and 0<=row['ra']<360
            first=actual['rows'][0]
            if name=='tess':
                assert abs(first['period']-6.267823)<.01
                assert len(first['rawDepths'])>=3
            if name=='wise':
                assert len(first['points'])>=6 and first['motion'][0]<-7
            if name=='roman':
                assert all((c.ROOT/r['preview']).exists() for r in actual['rows'])
            print(name,actual['count'],len(actual['rows']),'PASS')
        for name in sky_learning.SPECS:
            report=getattr(sky_learning,name)(c.ROOT)
            if report['samples']<12 or report['groups']<4:
                assert 'model' not in report
                continue
            model=report['model']
            assert 0<model['holdout']<model['samples']
            assert len(model['weights'])==16 and model['formula']
            json.dumps(report,allow_nan=False)
            assert all(v['priority']>=0 for v in report['predictions'].values())
            print(name,model['samples'],'observations, holdout and forecasts PASS')
    # Confirmed planets must pass every check the data can decide. A varying star must not.
    import transits
    planets=0
    for path in sorted(c.ROOT.glob('tess*_lc.fits')):
        x,raw,star=transits.read(path)
        row=transits.vet(x,raw,star)
        if star['tic'] in [t for t,_ in c.TARGETS]:
            assert all(v['passed'] is not False for v in row['checks']),(star,row['checks'])
            assert transits.near(x,transits.flatten(raw),row['period'],row['duration'])[1]>=7
            planets+=1
        if star['tic']==231671734:
            assert {v['name']:v['passed'] for v in row['checks']}['Not the star itself varying'] is False
    assert planets==4
    print('Planet screening on four confirmed planets PASS')
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        with patch('observatory.PYTHON',Path(c.__file__)),patch('threading.Thread.start'):
            root=Path(folder)
            (root/'report.json').write_text('{}')
            queue=Observatory(root)
            assert queue.toggle() and Observatory(root).state()['paused']
            assert queue.toggle() and not queue.state()['paused']
            print('Queue pause and resume PASS')

if __name__=='__main__':verify()
