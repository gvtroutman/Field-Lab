"""Read-only evidence briefing for the six built-in guided experiments."""
from contextlib import closing
from hashlib import sha256
import json
import re
import sqlite3

import prior_art
import experiment_library
from qwxrk import encode, require, validate


# Only use related director modules. Unrelated studies do not inherit a topic.
TOPICS = {"rain@1": ("water", "inward"), "transit@1": ("tess", "corrected"),
          "cubes@1": ("shape", "axis"), "simulation@1": ("water", "inward")}
SCOPE = {
    "rain@1": "Simulation · fixed runoff model. A capacity threshold does not establish field performance.",
    "simulation@1": "Simulation · one seeded search cannot establish an optimum.",
    "paired@1": "Supplied pairs · check whether the source is synthetic or measured. An association does not establish cause.",
    "transit@1": "Observation summary · folded brightness bins cannot identify the cause of a dip.",
    "grid@1": "Mathematical check · a failed arrangement cannot establish impossibility.",
    "cubes@1": "Mathematical check · one valid counterexample can refute a universal claim.",
}
FOLLOW = {
    "paired@1": "Varying site sizes can dominate the pooled mean. Check the direction after excluding each site.",
    "rain@1": "A single capacity cannot locate a threshold. Bracket the minimum on the same layout, then test measured inflow.",
    "transit@1": "Window choice can change the depth. Repeat with a narrower window and compare a shifted control.",
    "grid@1": "One arrangement cannot establish impossibility. Move one point and recount collinear triples.",
    "cubes@1": "One pair tests one counterexample. Preserve exposed area and try a different connected shape.",
    "simulation@1": "A single seed can favor one design. Retest on an independent seed with the same target.",
}


def history(folder, project, exclude=None):
    path = folder/"notebooks.sqlite"
    if not path.is_file():
        return []
    matches, rejected = [], set()
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        for date, raw in db.execute("SELECT created,body FROM entries WHERE book IS NOT ? ORDER BY id DESC LIMIT 100", (exclude,)):
            row = json.loads(raw)
            # Newest first, so a cycle's rejection is seen before the run it rejects.
            rejected.add(row.get("cycle", {}).get("rejected"))
            old = row.get("project")
            if not old or any(old.get(k) != project[k] for k in ("plugin", "method", "requirements")):
                continue
            if encode(old["inputs"]) != encode(project["inputs"]):
                continue
            ref = sha256(encode(old)).hexdigest()
            matches.append(dict(date=date, status="failed" if ref in rejected else row["kind"], ref=ref,
                                result=row.get("receipt", {}).get("observed")))
    return matches


def director_note(folder, topic):
    path = folder/"reports"/"director.json"
    if not path.is_file():
        return ""
    data = json.loads(path.read_bytes())
    if data.get("blocked"):
        return "The director has unresolved audit issues. Check the report before advancing a claim."
    for row in data["review"]:
        if row["name"] == topic:
            questions = row.get("questions", [])
            if questions:
                return max(questions, key=lambda q: q["priority"])["action"][:360]
            return row["action"][:360]
    return ""


def literature(folder, topic, feature, text):
    refs = prior_art.collect(folder/"literature", topic, {"feature": feature})
    terms = set(re.findall(r"[a-z]{4,}", text.lower())) - {"does","what","than","with","that","from","this"}
    papers = []
    for p in refs["papers"]:
        overlap = sorted(terms.intersection(re.findall("[a-z]+", p["title"].lower())))
        papers.append(dict(title=p["title"][:200], url=p["url"], overlap=overlap[:8],
                           source=p["origins"][0]["source"]))
    papers.sort(key=lambda p: -len(p["overlap"]))
    return papers[:3]


def brief(folder, project):
    validate(project)
    plugin = project["plugin"]
    require(plugin in FOLLOW, "Choose a guided method.")
    errors = []
    def read(label, fn, fallback):
        try:
            return fn()
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError, IndexError):
            errors.append(label+" unavailable")
            return fallback

    runs = read("Notebook history", lambda: history(folder, project), [])
    papers, director = [], ""
    if plugin in TOPICS:
        topic, feature = TOPICS[plugin]
        director = read("Director report", lambda: director_note(folder, topic), "")
        papers = read("Literature cache", lambda: literature(
            folder, topic, feature, project["question"]+" "+project["hypothesis"]), [])
    follow = FOLLOW[plugin]
    cycle = plugin == "rain@1"
    if plugin == "paired@1":
        pairs = project["inputs"].get("pairs", [])
        require(isinstance(pairs, list) and all(isinstance(p,list) and len(p)==4 and isinstance(p[0],str)
                                                for p in pairs), "Check the paired data.")
        sites = {p[0] for p in pairs}
        cycle = len(sites) >= 2
        if not cycle:
            follow = "Only one site is represented. Collect another site before testing site dependence."
    if any(r["status"] in ("failed","mismatch") for r in runs):
        follow = "An earlier identical input failed or disagreed. Inspect that record before extending this study. "+follow
        cycle = False
    elif runs:
        follow = "These inputs have been used before. Replays do not add independent evidence. "+follow
    examples = []
    for entry in experiment_library.catalog():
        if entry["plugin"] != plugin:
            continue
        sample = json.loads(entry["file"])
        examples.append(dict(path=entry["path"], question=sample["question"][:200],
                             same=encode(sample["inputs"]) == encode(project["inputs"]),
                             source=sample["sources"][:180]))
    result = dict(plugin=plugin, scope=SCOPE[plugin], inputs=sha256(encode(project["inputs"])).hexdigest(),
                  examples=examples, runs=runs[:3], count=len(runs), papers=papers, director=director,
                  follow=follow, cycle=cycle, errors=errors)
    result["fingerprint"] = sha256(encode(result)).hexdigest()
    return result
