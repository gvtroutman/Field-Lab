"""Fetch a fixed, small, unselected SDSS reference set for morphology learning."""
import csv
import time
from PIL import Image
import citizen


def references(root):
    with (root/'gz2-sample.csv').open() as f:
        records=list(csv.DictReader(f))
    for r in records[:2400:50]:
        path=root/('ref-'+r['dr7objid']+'.jpg')
        if not path.exists():
            time.sleep(.25)
            url=f"https://skyserver.sdss.org/dr18/SkyServerWS/ImgCutout/getjpeg?ra={float(r['ra']):.6f}&dec={float(r['dec']):.6f}&scale=0.4&width=240&height=240"
            try:
                citizen.cache(path,url,500000)
                with Image.open(path) as im:im.verify()
            except Exception as exc:
                print('SDSS reference unavailable',r['dr7objid'],str(exc)[:100],flush=True)
                continue
        yield path,r


if __name__=='__main__':
    print(len(list(references(citizen.ROOT))))
