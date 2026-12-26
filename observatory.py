"""Local review API and single-process, finite archive queue."""
import json
import os
from pathlib import Path
import subprocess
import threading
import time

ROOT=Path(__file__).resolve().parent
PYTHON=ROOT/'.venv'/'sky'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
NAMES=('wise','tess','galaxy','roman')
LIMIT=4
INTERVAL=1200
STAR_BATCHES=30   # Keep in step with transits.BATCHES, which needs the sky interpreter to import.
STAR_INTERVAL=300


class Observatory:
    def __init__(self,folder):
        self.folder=folder
        self.pause=folder/'citizen.paused'
        self.active=False
        self.lock=threading.Lock()
        self.spectral_lock=threading.Lock()
        self.failed=False
        self.enabled=PYTHON.exists() and (folder/'report.json').exists()
        if self.enabled:
            threading.Thread(target=self.schedule,daemon=True).start()

    def spectral(self, refresh=False):
        path=self.folder/'spectral.json'
        if refresh:
            if not PYTHON.exists():
                return dict(error='Install the sky environment to run these searches.')
            if not self.spectral_lock.acquire(blocking=False):
                return dict(error='A wavelength search is already running.')
            try:
                self.folder.mkdir(parents=True,exist_ok=True)
                with (self.folder/'citizen.log').open('a') as log:
                    subprocess.run([str(PYTHON),str(ROOT/'spectral.py'),str(self.folder)],
                                   stdout=log,stderr=log,timeout=120,check=True)
            except (OSError,subprocess.SubprocessError):
                return dict(error='Search failed. See citizen.log for details.')
            finally:
                self.spectral_lock.release()
        return json.loads(path.read_text()) if path.exists() else {}

    def reports(self):
        return {name:[json.loads(p.read_text()) for p in sorted(self.folder.glob(name+'-[0-3].json'))]
                for name in NAMES}

    def stars(self):
        reports=[json.loads(p.read_text()) for p in self.folder.glob('transits-*.json')]
        return dict(limit=STAR_BATCHES,batches=len(reports),
                    rows=[dict(r,batch=b['batch'],processed=b['created']) for b in sorted(reports,key=lambda b:b['batch']) for r in b['rows']])

    def models(self):
        path=self.folder/'sky-models.json'
        return json.loads(path.read_text()) if path.exists() else {}

    def state(self):
        models=self.models()
        for data in models.values():data.get('model',{}).pop('weights',None)
        return dict(reports=self.reports(),models=models,active=self.active,paused=self.pause.exists(),
                    failed=self.failed,enabled=self.enabled,limit=LIMIT,stars=self.stars())

    def toggle(self):
        if not self.enabled:return False
        with self.lock:
            if self.pause.exists():self.pause.unlink()
            else:self.pause.touch()
        return True

    def schedule(self):
        while True:
            for i in range(LIMIT):
                if not all((self.folder/f'{name}-{i}.json').exists() for name in NAMES):break
            else:
                if not (self.folder/'sky-models.json').exists() and not self.pause.exists():
                    with (self.folder/'citizen.log').open('a') as log:
                        subprocess.run([str(PYTHON),str(ROOT/'sky_learning.py'),str(self.folder)],
                                       stdout=log,stderr=log,timeout=480)
                return self.scan()
            with self.lock:
                self.active=not self.pause.exists()
            if not self.active:
                time.sleep(5)
                continue
            try:
                with (self.folder/'citizen.log').open('a') as log:
                    subprocess.run([str(PYTHON),str(ROOT/'citizen.py'),str(self.folder),str(i)],
                        stdout=log,stderr=log,check=True,timeout=480)
                self.failed=not all((self.folder/f'{name}-{i}.json').exists() for name in NAMES)
            except (subprocess.SubprocessError,OSError):
                self.failed=True
            finally:
                self.active=False
            time.sleep(INTERVAL)

    def followup(self):
        if (self.folder/'gz2-sample.csv').exists():
            with (self.folder/'citizen.log').open('a') as log:
                subprocess.run([str(PYTHON),str(ROOT/'sky_followup.py'),str(self.folder)],
                               stdout=log,stderr=log,timeout=90)

    def scan(self):
        # After the four survey rounds, vet more stars. Each batch is saved, so a restart continues.
        self.followup()
        misses=0
        for i in range(STAR_BATCHES):
            while not (self.folder/f'transits-{i}.json').exists():
                with self.lock:
                    self.active=not self.pause.exists()
                if not self.active:
                    time.sleep(5)
                    continue
                try:
                    with (self.folder/'citizen.log').open('a') as log:
                        subprocess.run([str(PYTHON),str(ROOT/'transits.py'),str(self.folder),str(i)],
                                       stdout=log,stderr=log,check=True,timeout=1200)
                    self.failed=False
                    self.followup()
                    misses=0
                except (subprocess.SubprocessError,OSError):
                    self.failed=True
                    misses+=1
                finally:
                    self.active=False
                if misses>=5:return
                time.sleep(STAR_INTERVAL)
