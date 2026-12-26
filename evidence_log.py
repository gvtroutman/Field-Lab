"""Local receipts and attributed review notes for portable studies."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
import sys

REVIEW_TYPES = ("independent replication", "physical test", "dispute", "refutation", "correction")
SOURCES = {
    "holdout@1": ("tess_holdout.py", "discovery_replay.py", "discovery_protocol.json",
                  "research/validation71/events.json", "research/validation71/source.json"),
    "catchment@1": ("study_series.py", "examples/rain.qwxrk"),
    "forecast@1": ("tess_forecast.py", "examples/forecast-events.json"),
    "sector@1": ("study_series.py", "examples/tess-events.json"),
    "ribs@1": ("study_series.py", "experiments.py", "thermal_lab/design.json"),
    "rain@1": ("flagship.py", "experiments.py"),
    "grid@1": ("flagship.py",),
    "transit@1": ("flagship.py",),
    "simulation@1": ("questions.py", "experiments.py", "modules.py", "research.py",
                     "sensitivity.py", "voxel_lab.py", "conjectures.py", "lab/geometry.py"),
    "paired@1": ("replication.py",),
    "cubes@1": ("check_geometry.py",),
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def source_hashes(plugin):
    root = Path(__file__).resolve().parent
    files = {"qwxrk.py": root/"qwxrk.py"}
    for name in SOURCES.get(plugin.id, ()):
        files[name] = root/name
    code = getattr(plugin.run, "__code__", None)
    if code and plugin.id not in SOURCES:
        files["plugin"] = Path(code.co_filename)
    return {name: digest(path.read_bytes()) for name, path in files.items() if path.is_file()}


def differences(a, b, path=""):
    """Yield JSON pointers under the same strict comparison used by portable replay."""
    if type(a) is type(b):
        if type(a) is dict:
            for key in sorted(a.keys() | b.keys()):
                pointer = path + "/" + key.replace("~", "~0").replace("/", "~1")
                if key not in a or key not in b:
                    yield pointer
                else:
                    yield from differences(a[key], b[key], pointer)
            return
        if type(a) is list:
            for i in range(max(len(a), len(b))):
                pointer = path + "/" + str(i)
                if i >= min(len(a), len(b)):
                    yield pointer
                else:
                    yield from differences(a[i], b[i], pointer)
            return
        if json.dumps(a) == json.dumps(b):
            return
    yield path


def receipt(project, info, source, encode):
    expected = project.get("expected", info["result"])
    recorded = dict(project, expected=expected)
    paths = []
    count = 0
    if info["status"] == "mismatch":
        for pointer in differences(expected, info["result"]):
            count += 1
            if count <= 10:
                paths.append(pointer[:256])
    versions = {name: sys.modules[name].__version__ for name in
                ("numpy", "scipy", "trimesh", "skimage") if name in sys.modules and hasattr(sys.modules[name], "__version__")}
    return dict(format="qwxrk-receipt/1", created=now(), kind=info["status"],
                project=digest(encode(recorded)), revision=project["revision"],
                parent=project.get("parent"), plugin=project["plugin"],
                inputs=digest(encode(project["inputs"])), expected=digest(encode(expected)),
                observed=digest(encode(info["result"])), differenceCount=count, firstDifferences=paths,
                python=platform.python_version(), system=platform.system(), packages=versions, sources=source)


class Journal:
    def __init__(self, folder):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder/"evidence.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS events(
                    id INTEGER PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS by_project ON events(project,id);
            """)

    def append(self, event):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO events(project,kind,body) VALUES(?,?,?)",
                       (event["project"], event["kind"], json.dumps(event, allow_nan=False)))

    def annotate(self, fingerprint, fields):
        limits = dict(kind=32, reviewer=120, citation=500, note=2000)
        if (not isinstance(fields, dict) or fields.keys() != limits.keys()
                or fields["kind"] not in REVIEW_TYPES or any(
                    not isinstance(fields[k], str) or not 0 < len(fields[k].strip()) <= limit
                    for k, limit in limits.items())):
            raise ValueError("Supply a review type, reviewer, evidence reference and finding.")
        self.append(dict(format="qwxrk-review/1", created=now(), project=fingerprint,
                         **{k: v.strip() for k, v in fields.items()}))

    def history(self, fingerprint, full=False):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN")
            counts = dict(db.execute("SELECT kind,count(*) FROM events WHERE project=? GROUP BY kind",
                                     (fingerprint,)))
            rows = db.execute("SELECT id,body FROM events WHERE project=? ORDER BY id DESC LIMIT ?",
                              (fingerprint, -1 if full else 20))
            events = [dict(json.loads(body), id=i) for i, body in rows]
        return dict(format="qwxrk-history/1", project=fingerprint, counts=counts, events=events,
                    total=sum(counts.values()), needsReview=any(
                        k in counts for k in ("mismatch", "dispute", "refutation", "peer concern")))
