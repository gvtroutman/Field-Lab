"""Serve only completed reports and serialize low-frequency background rebuilds."""
import json
from pathlib import Path
import subprocess
import sys
import threading
import time


class Desk:
    def __init__(self,folder):
        self.folder=folder.resolve()
        if not (self.folder/'research.sqlite').is_file():
            raise ValueError('Research desk requires the coordinator data directory')
        self.root=self.folder/'reports'
        self.root.mkdir(exist_ok=True)
        self.lock=threading.Lock()
        self.error=None
        threading.Thread(target=self.schedule,daemon=True).start()

    def schedule(self):
        while True:
            path=self.root/'summary.json'
            stamp=path.stat().st_mtime if path.exists() else 0
            models=self.folder/'sky'/'sky-models.json'
            if time.time()-stamp>=21600 or (models.exists() and models.stat().st_mtime>stamp):
                self.run()
            time.sleep(900)

    def run(self):
        if not self.lock.acquire(blocking=False):return False
        self.error=None
        def worker():
            try:
                with (self.root/'build.log').open('a') as log:
                    subprocess.run([sys.executable,str(Path(__file__).with_name('studies.py')),str(self.folder),'--literature'],
                                   stdout=log,stderr=log,timeout=600,check=True)
            except (OSError,subprocess.SubprocessError):
                self.error='Report build failed. See reports/build.log. The previous report is still available.'
            finally:self.lock.release()
        threading.Thread(target=worker,daemon=True).start()
        return True

    def state(self):
        p=self.root/'summary.json'
        return dict(running=self.lock.locked(),error=self.error,
                    report=json.loads(p.read_text(encoding='utf8')) if p.exists() else None)
