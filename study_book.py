"""Local, append-only research notebooks for desktop portable projects."""
from contextlib import closing
from html import escape
from hashlib import sha256
from io import BytesIO
import json
import sqlite3
from statistics import median, stdev
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

import paired_stats
from evidence_log import now, digest
from qwxrk import encode, require


class Books:
    def __init__(self, folder):
        self.path = folder / "notebooks.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY, book TEXT NOT NULL, created TEXT NOT NULL,
                title TEXT NOT NULL, body TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS book_entries ON entries(book,id);
            """)

    def titles(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [dict(id=k, title=t, created=c) for k,t,c in db.execute(
                "SELECT book,title,created FROM entries WHERE id IN "
                "(SELECT max(id) FROM entries GROUP BY book) ORDER BY id DESC")]

    def read(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT created,body FROM entries WHERE book=? ORDER BY id", (key,))
            entries = [dict(json.loads(body), created=date) for date,body in rows]
        require(entries, "Notebook not found.")
        return entries

    def append(self, key, entry):
        with closing(sqlite3.connect(self.path)) as db, db:
            if key == "new":
                require("project" in entry, "Run a study first.")
                key = uuid4().hex
                title = entry["project"]["question"][:120]
            else:
                previous = db.execute("SELECT title FROM entries WHERE book=? LIMIT 1", (key,)).fetchone()
                require(previous, "Notebook not found.")
                title = previous[0]
            db.execute("INSERT INTO entries(book,created,title,body) VALUES(?,?,?,?)",
                       (key, now(), title, json.dumps(entry, allow_nan=False)))
        return key

    def note(self, key, data):
        require(isinstance(data, dict) and data.get("kind") in
                ("Assumption", "Observation", "Conclusion", "Open question", "Failed attempt")
                and isinstance(data.get("text"), str) and 0 < len(data["text"].strip()) <= 4000,
                "Choose a category and write a note of up to 4,000 characters.")
        return self.append(key, dict(kind=data["kind"], text=data["text"].strip()))

    def run(self, key, registry, project):
        if key != "new":
            require(any(t["id"] == key for t in self.titles()), "Notebook not found.")
        registry.process(project)  # Validate structure before retaining a snapshot.
        try:
            info = registry.process(project, True)
        except ValueError as exc:
            key = self.append(key, dict(kind="failed", project=project, text=str(exc)[:1000]))
            return dict(error=str(exc), book=key)
        snapshot = dict(project, expected=project.get("expected", info["result"]))
        entry = dict(kind=info["status"], project=snapshot, receipt=info["receipt"])
        if info["status"] == "mismatch":
            entry["observed"] = info["result"]
        info["book"] = self.append(key, entry)
        return info


def analysis(project, result):
    """Describe observations without treating repeated replays as new samples."""
    if project["plugin"] != "paired@1":
        return [], []
    rows = project["inputs"]["pairs"]
    values = [b-a for _,_,a,b in rows]
    unit = result["unit"]
    spread = f"{stdev(values):.6g} {unit}" if len(rows)>1 else "undefined for one pair"
    lines = [f"{len(rows)} matched pairs from {len({r[0] for r in rows})} sites",
             f"Mean change {result['mean_change']:.6g} {unit} · Median {median(values):.6g} {unit}",
             f"Sample standard deviation of changes — {spread}",
             "Each pair has equal weight. Repeated measurements at a site may be dependent."]
    return lines, [("B higher", result["higher"]), ("Tied", result["tied"]), ("B lower", result["lower"])]


def render(entries, *, analyses=None):
    html, md = [], []

    def heading(level, text):
        html.append(f"<h{level}>{escape(text)}</h{level}>")
        md.append("#"*level+" "+text)

    def block(text):
        html.append("<pre>"+escape(text)+"</pre>")
        md.append("\n".join("    "+line for line in text.replace("\r","\n").split("\n")))

    heading(1, "Research notebook")
    runs = [e for e in entries if "project" in e]
    block(runs[0]["project"]["question"])
    counts = [(label, sum(e["kind"] == k for e in runs)) for k,label in
              (("computed","Calculations"),("match","Replay matches"),("mismatch","Differences"),("failed","Failed attempts"))]

    def bars(series):
        total = sum(n for _,n in series)
        for label,n in series:
            html.append(f'<div>{label} · {n}<meter min="0" max="{total}" value="{n}"></meter></div>')
            md.append(f"- {label} — {n}")

    bars(counts)
    block("Replay checks a calculation. It does not add independent observations.")
    for i,entry in enumerate(entries,1):
        heading(2, f"{i:02} · {entry['kind']} · {entry['created']}")
        if "project" in entry:
            p = entry["project"]
            block(f"Revision {p['revision']} · {p['plugin']}\nProject SHA-256 {digest(encode(p))}"
                  + ("\nParent "+p["parent"] if "parent" in p else ""))
            for field in ("question","hypothesis","method","requirements","sources","credit","notes"):
                if p[field]:
                    block(field.title()+"\n"+p[field])
            if "receipt" in entry:
                result = entry.get("observed", p["expected"])
                lines, chart = analysis(p, result)
                if lines:
                    block("\n".join(lines))
                    bars(chart)
                    if entry["kind"] in ("computed", "match"):
                        stats = paired_stats.summarize(p["inputs"])
                        fragment, text = paired_stats.report(stats)
                        html.append(fragment)
                        md.append("\n".join("    "+line for line in text.replace("\r","\n").split("\n")))
                        if analyses is not None:
                            analyses[i] = stats
                block("Observed result\n"+json.dumps(result, ensure_ascii=False, indent=2))
                if "observed" in entry:
                    block("Recorded result differed\n"+json.dumps(p["expected"], ensure_ascii=False, indent=2))
            html.append("<details><summary>Inputs</summary>")
            block("Inputs\n"+json.dumps(p["inputs"], ensure_ascii=False))
            html.append("</details>")
        if "text" in entry:
            block(entry["text"])
    style = """body{font:16px/1.55 system-ui;color:#242139;margin:32px auto;padding:0 20px;max-width:780px}
    h1{letter-spacing:-.04em}h2{font-size:17px;border-top:1px solid #ccc;padding-top:20px;color:#53408e}
    pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}pre::first-line{font-weight:600}
    meter{display:block;width:100%;height:14px;margin-bottom:9px}summary{cursor:pointer}
    @media print{h2{break-after:avoid}body{font-size:11pt;margin:0}}"""
    return ("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport "
            "content='width=device-width,initial-scale=1'><title>Research notebook</title>"
            "<style>"+style+"</style><body>"+"".join(html)+"</body></html>", "\n\n".join(md)+"\n")


def package(entries):
    analyses = {}
    page, markdown = render(entries, analyses=analyses)
    from dataset_import import export_pairs
    data = BytesIO()
    hashes = {}

    def write(name, content):
        raw = content.encode("utf8") if isinstance(content, str) else content
        hashes[name] = sha256(raw).hexdigest()
        archive.writestr(name, raw)

    with ZipFile(data,"w",compression=ZIP_DEFLATED) as archive:
        write("notebook.html", page)
        write("notebook.md", markdown)
        write("entries.json", json.dumps(dict(format="qwxrk-notebook/1", entries=entries)))
        for i, stats in analyses.items():
            write(f"analysis/{i:04}.json", json.dumps(stats, allow_nan=False, indent=2))
        for i,e in enumerate(entries,1):
            if "project" in e:
                project = e["project"]
                write(f"projects/{i:04}.qwxrk", encode(project))
                if project["plugin"] == "paired@1" and e["kind"] != "failed":
                    inputs = project["inputs"]
                    write(f"data/{i:04}.json", export_pairs(inputs, "json"))
                    try:
                        csv = export_pairs(inputs)
                    except ValueError:
                        continue  # Preserve JSON only for formula-like identifiers.
                    write(f"data/{i:04}.csv", csv)
        write("README.txt", """Open notebook.html for methods, units, sources, notes and recorded outcomes.
Each numbered project corresponds to an entry in entries.json. Replay .qwxrk files
in Portable projects. Failed runs and mismatches are retained for inspection.
For computed and matching paired runs, analysis/ contains derived estimates,
95% t intervals and site omissions. See notebook.html for assumptions. These
are calculated on export. The checker verifies their file hashes and only
recomputes the original paired summary.
For successful paired calculations data/ contains [site, pair ID, A, B] rows.
JSON preserves ID strings. Import CSV identifiers as text to keep leading zeros.
CSV is omitted for formula-like IDs. Check reuse terms before sharing any data.

From a trusted qwxrk lab installation run python tools/check_pairs.py PATH_TO_ZIP
to check file hashes and recompute paired B minus A summaries. The checker uses
Python 3.12 without extra packages. Internal hashes detect accidental changes.
They cannot authenticate a sender or validate a study design.
""")
        archive.writestr("checksums.json", json.dumps(hashes, indent=2, sort_keys=True))
    return data.getvalue()
