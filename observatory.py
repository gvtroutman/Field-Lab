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


class Observatory:
    def __init__(self,folder):
        self.folder=folder
        self.pause=folder/'citizen.paused'
        self.active=False
        self.lock=threading.Lock()
        self.failed=False
        self.enabled=PYTHON.exists() and (folder/'report.json').exists()
        if self.enabled:
            threading.Thread(target=self.schedule,daemon=True).start()

    def reports(self):
        return {name:[json.loads(p.read_text()) for p in sorted(self.folder.glob(name+'-[0-3].json'))]
                for name in NAMES}

    def models(self):
        path=self.folder/'sky-models.json'
        return json.loads(path.read_text()) if path.exists() else {}

    def state(self):
        models=self.models()
        for data in models.values():data.get('model',{}).pop('weights',None)
        return dict(reports=self.reports(),models=models,active=self.active,paused=self.pause.exists(),
                    failed=self.failed,enabled=self.enabled,limit=LIMIT)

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
                return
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
