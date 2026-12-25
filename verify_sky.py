"""Offline checks for the first cached public-data batch. Run with the sky interpreter."""
import json
from pathlib import Path
from unittest.mock import patch
import citizen as c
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
