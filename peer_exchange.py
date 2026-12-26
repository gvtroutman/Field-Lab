"""Offline, data-only peer review of one portable project revision."""
from contextlib import closing
from io import BytesIO
import json
import sqlite3
from zipfile import ZipFile, ZIP_DEFLATED

from evidence_log import digest, now
from qwxrk import decode, encode, require, validate

FORMAT = "qwxrk-peer/1"
FIELDS = dict(reviewer=120, disclosure=500, assessment=2000, reference=500, proposal=1500)
DECISIONS = ("No change requested", "Request revision", "Unable to assess")


def text(value, limit):
    require(isinstance(value, str) and value.strip() and len(value) <= limit,
            f"Complete each field using at most {limit} characters.")
    return value.strip()


def receipt(journal, project, replay=False):
    require(isinstance(project, str) and len(project) == 64, "Select a recorded revision.")
    with closing(sqlite3.connect(journal.path)) as db:
        row = db.execute("""SELECT body FROM events WHERE project=? AND
            (kind IN ('match','mismatch') OR (kind='computed' AND ?=0))
            ORDER BY id DESC LIMIT 1""", (project, replay)).fetchone()
    require(row, "Replay the recorded project locally before preparing a review.")
    return json.loads(row[0])


def kit(journal, project):
    validate(project)
    require("expected" in project, "Save a result first.")
    raw = encode(project)
    key = digest(raw)
    receipt(journal, key)
    data = BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as z:
        z.writestr("study.qwxrk", raw)
        z.writestr("README.txt", f"""qwxrk lab | Offline peer review
Revision {project['revision']} | {project['plugin']}
Project SHA-256 {key}

This file contains the project's full inputs. Handle it under the agreed terms.
Extract this ZIP. In an updated qwxrk lab, open Research desk > Portable projects
> Open .qwxrk and choose study.qwxrk. Inspect the question, source, assumptions,
units and recorded result. Compare the project SHA-256 in Evidence history.
Choose whether to store a notebook, then Replay locally. If the plugin is missing,
report the blocker privately. Never install code from an untrusted sender.

Under Evidence history > Exchange peer review, choose Write a review.
Describe the evidence, disagreements, proposed changes and limitations.
A matching replay repeats a calculation. Independent replication needs new evidence.
A mismatch is worth reporting. The return includes your text, the project ID,
replay outcome and result hashes. It does not include the raw inputs.
Review the JSON before sharing it privately. Import adds your report to the
recipient's evidence history and its downloads. Agree on permission before sharing.
No files are sent automatically.
""")
    return data.getvalue()


def validate_report(report, local):
    required = {"format","project","expected","observed","outcome","decision",*FIELDS}
    require(isinstance(report, dict) and set(report) == required and report["format"] == FORMAT,
            "Choose a qwxrk peer review JSON file.")
    require(report["project"] == local["project"] and report["expected"] == local["expected"],
            "This review belongs to a different project or revision.")
    observed = report["observed"]
    require(isinstance(observed,str) and len(observed)==64 and all(c in "0123456789abcdef" for c in observed),
            "Invalid observed result hash.")
    require(report["outcome"] == ("match" if observed == local["expected"] else "mismatch"),
            "Reported outcome conflicts with the result hashes.")
    require(report["decision"] in DECISIONS, "Select a recommendation.")
    for key, limit in FIELDS.items():
        require(text(report[key], limit) == report[key], "Unexpected surrounding whitespace.")
    return report


def exchange(journal, payload):
    require(isinstance(payload,dict), "Expected a review request.")
    action = payload.get("action")
    key = payload.get("project")
    local = receipt(journal, key, action=="write")
    if action == "write":
        fields = {k:text(payload.get(k),limit) for k,limit in FIELDS.items()}
        report = dict(format=FORMAT,project=key,expected=local["expected"],observed=local["observed"],
                      outcome=local["kind"],decision=payload.get("decision"),**fields)
        return validate_report(report, local)
    if action in ("preview","import"):
        if action == "preview":
            require(isinstance(payload.get("raw"), str), "Choose a peer review JSON file.")
            return validate_report(decode(payload["raw"]), local)
        report = validate_report(payload.get("report"), local)
        flag = report["outcome"] == "mismatch" or report["decision"] != DECISIONS[0]
        event = dict(format=FORMAT, project=key,kind="peer concern" if flag else "peer review",
                     review=digest(encode(report)),report=report)
    elif action == "respond":
        event = dict(format="qwxrk-response/1",project=key,kind="author response",
                     review=text(payload.get("review"),64),author=text(payload.get("author"),120),
                     response=text(payload.get("response"),2000))
    else:
        raise ValueError("Unknown review operation.")
    with closing(sqlite3.connect(journal.path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT body FROM events WHERE project=? AND kind IN ('peer concern','peer review','author response')",(key,))
        events = (json.loads(body) for body, in rows)
        linked = [e for e in events if e["review"] == event["review"]]
        if action == "import":
            require(not linked,"This review is already in the evidence history.")
        else:
            require(any("report" in e for e in linked),"Choose an imported review for this revision.")
            require(not any(all(e.get(k)==v for k,v in event.items()) for e in linked),
                    "This response is already recorded.")
        db.execute("INSERT INTO events(project,kind,body) VALUES(?,?,?)",
                   (key,event["kind"],json.dumps(dict(event,created=now()))))
    return journal.history(key)
