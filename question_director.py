"""One local, durable, bounded queue for natural-language research campaigns."""
from contextlib import contextmanager
import json
import sqlite3
import threading
import time
import traceback

import question_campaign as campaign
import questions


def prepare(data):
    question = data.get("question")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1000:
        raise ValueError("Enter a question of up to 1,000 characters.")
    budget, rounds = data.get("budget"), data.get("rounds")
    if type(budget) is not int or not 0 <= budget <= 6 or type(rounds) is not int or not 1 <= rounds <= 3:
        raise ValueError("Choose 0 to 6 follow-ups and 1 to 3 rounds.")
    spec = data.get("spec")
    if spec is not None:
        if not isinstance(spec, dict) or spec.get("lab") not in ("network", "water", "acoustic"):
            raise ValueError("Unsupported campaign settings.")
        questions.validate(spec)
        spec = {k: spec[k] for k in ("lab", "metric", "setting", "op", "target")}
    history = data.get("history", [])
    if not isinstance(history, list) or len(history) > 24:
        raise ValueError("Invalid campaign history.")
    return dict(question=question.strip(), spec=spec, budget=budget,
                rounds=rounds if budget else 1, useMemory=data.get("useMemory", True) is True,
                history=history if data.get("useMemory", True) is True else [])


def priority(result):
    c = result["campaign"]
    runs = c["runs"]
    if c.get("spec"):
        outcomes = {}
        for r in runs:
            if "hits" in r:
                outcomes.setdefault(r["setting"], set()).add(bool(r["hits"]))
        if any(len(v) > 1 for v in outcomes.values()):
            return 3, "Conflicting results at the same setting"
    elif any("error" in r for r in runs):
        return 3, "Probe the boundary of a failed model check"
    elif result["plan"]["kind"] == "numeric":
        lo, _, hi = runs[0]["quantiles"]
        if any(not lo <= r["mean"] <= hi for r in runs[1:]):
            return 3, "Investigate an outlying model response"
    return 1, "Open follow-up from the previous round"


def advance(request, result, index):
    if result is None:
        result = campaign.run(request, index)
        if "reason" in result:
            return result
    else:
        c = result["campaign"]
        memory = campaign.recall(request["history"], c.get("spec"), result.get("plan"))
        campaign.adapt(result, c, request["budget"], memory)
    c = result["campaign"]
    c["memoryEnabled"] = request["useMemory"]
    rounds = c.setdefault("rounds", [])
    rounds.append(dict(c["adaptive"], completed=time.time()))
    c["adaptive"] = dict(c["adaptive"], used=sum(r["used"] for r in rounds),
                         budget=request["budget"] * request["rounds"],
                         finding=" ".join(f"Round {i}: {r['finding']}" for i, r in enumerate(rounds, 1)
                                          if r["finding"]))
    return result


class Director:
    def __init__(self, folder, slot):
        self.path = folder / "question_queue.sqlite"
        self.index = folder / "reports" / "summary.json"
        self.slot = slot
        self.stop = threading.Event()
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, request TEXT, state TEXT,
                    rank INTEGER, note TEXT, attempts INTEGER DEFAULT 0, cap INTEGER,
                    budget INTEGER, result TEXT, updated REAL, summary TEXT DEFAULT '');
                CREATE TABLE IF NOT EXISTS control (id INTEGER PRIMARY KEY, paused INTEGER);
                INSERT OR IGNORE INTO control VALUES(1,0);
            """)
            db.execute("""UPDATE queue SET state=CASE WHEN state='stopping' THEN 'cancelled'
                       WHEN attempts<cap THEN 'queued' ELSE 'interrupted' END,
                       note='Interrupted during the last round', updated=?
                       WHERE state IN ('running','stopping')""", (time.time(),))

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def handle(self, data):
        action = data.get("action")
        with self.transaction() as db:
            if action == "enqueue":
                job = prepare(data)
                if db.execute("SELECT count(*) FROM queue").fetchone()[0] >= 100:
                    raise ValueError("Queue storage full. Remove finished jobs to make space.")
                if db.execute("SELECT 1 FROM queue WHERE question=? AND state IN ('queued','running','stopping')",
                              (job["question"],)).fetchone():
                    raise ValueError("This question is already active.")
                db.execute("""INSERT INTO queue(question,request,state,rank,note,cap,budget,updated)
                           VALUES(?,?,'queued',2,'New question',?,?,?)""",
                           (job["question"], json.dumps(job, allow_nan=False), job["rounds"], job["budget"], time.time()))
            elif action in ("pause", "resume"):
                db.execute("UPDATE control SET paused=?", (action == "pause",))
            elif action in ("cancel", "remove", "report"):
                job = db.execute("SELECT * FROM queue WHERE id=?", (data.get("id"),)).fetchone()
                if not job:
                    raise ValueError("Question no longer in the queue.")
                if action == "report":
                    if not job["result"]:
                        raise ValueError("No completed report yet.")
                    return dict(result=json.loads(job["result"]))
                if action == "cancel" and job["state"] in ("queued", "running"):
                    state = "stopping" if job["state"] == "running" else "cancelled"
                    db.execute("UPDATE queue SET state=?,note='Cancellation requested',updated=? WHERE id=?",
                               (state, time.time(), job["id"]))
                elif action == "remove" and job["state"] not in ("queued", "running", "stopping"):
                    db.execute("DELETE FROM queue WHERE id=?", (job["id"],))
                else:
                    raise ValueError("That action is unavailable for this job.")
            elif action != "list":
                raise ValueError("Unknown queue action.")
            paused = bool(db.execute("SELECT paused FROM control").fetchone()[0])
            rows = db.execute("""SELECT id,question,state,rank,note,attempts,cap,budget,updated,summary,
                                  result IS NOT NULL AS ready FROM queue
                                  ORDER BY CASE WHEN state IN ('running','stopping') THEN 0
                                  WHEN state='queued' THEN 1 ELSE 2 END,
                                  CASE WHEN state='queued' THEN rank END DESC,
                                  CASE WHEN state='queued' THEN updated END ASC, updated DESC, id""")
            return dict(paused=paused, jobs=[dict(r) for r in rows])

    def step(self):
        if not self.slot.acquire(blocking=False):
            return False
        try:
            with self.transaction() as db:
                job = db.execute("""SELECT * FROM queue WHERE state='queued' AND
                                  (SELECT paused FROM control)=0 ORDER BY rank DESC, updated, id LIMIT 1""").fetchone()
                if not job:
                    return False
                db.execute("UPDATE queue SET state='running',attempts=attempts+1,updated=? WHERE id=?",
                           (time.time(), job["id"]))
            result = None
            state, rank, summary = "failed", 0, job["summary"]
            try:
                request = json.loads(job["request"])
                report = advance(request, json.loads(job["result"]) if job["result"] else None, self.index)
                if "reason" in report:
                    state, note = "needs details", report["reason"]
                else:
                    c = report["campaign"]
                    a = c["adaptive"]
                    c["rounds"][-1].update(priority=job["rank"], reason=job["note"])
                    summary = a["openQuestion"] or a["finding"] or c["finding"]
                    if a["openQuestion"] and job["attempts"] + 1 < job["cap"]:
                        state = "queued"
                        rank, note = priority(report)
                    else:
                        state = "completed"
                        note = "Round limit reached" if a["openQuestion"] else "No further checks selected"
                        if not a["openQuestion"] and ("error" in c["runs"][-1] or not request["budget"]):
                            note = a["stop"]
                        a["stop"] = note
                    report["at"] = int(time.time()*1000)
                    result = json.dumps(report, allow_nan=False)
            except Exception as exc:
                traceback.print_exc()
                state, note = "failed", str(exc)[:400] or "Campaign failed."
            with self.transaction() as db:
                if db.execute("SELECT state FROM queue WHERE id=?", (job["id"],)).fetchone()[0] == "stopping":
                    state, note = "cancelled", "Stopped after the active round"
                db.execute("""UPDATE queue SET state=?,rank=?,note=?,summary=?,result=coalesce(?,result),
                              updated=? WHERE id=?""", (state, rank, note, summary, result, time.time(), job["id"]))
            return True
        finally:
            self.slot.release()

    def watch(self):
        while not self.stop.wait(2):
            try:
                self.step()
            except sqlite3.Error:
                traceback.print_exc()


def attach(server, folder, slot):
    server.director = Director(folder, slot)
    threading.Thread(target=server.director.watch, daemon=True, name="Research director").start()
