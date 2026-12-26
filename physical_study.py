"""Local, portable tests of the two fixed engineering comparisons."""
import csv
from datetime import date, datetime, timezone
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
import secrets
from statistics import mean, stdev
import sys

from discovery_replay import ROOT, evaluate

PROTOCOL = json.loads((ROOT/"discovery_protocol.json").read_bytes())
CHANNELS = {"thermal": ["base_C", "ambient_C", "power_W", "air_m_s"],
            "water": ["caught_g", "input_g", "ambient_C", "tilt_deg"]}
METHOD = {
    "thermal": "A has four fins of height 6 and B has six of height 4. Use the same material, footprint, mounting and net power. Record steady temperatures and airflow. Score = net W / (base minus ambient in C). Compare B/A minus one.",
    "water": "A funnels to the center and B leaves three lanes straight. Use the same catchment, delivery pattern, duration and tilt. Tare before weighing. Score = collected / supplied mass. Compare B minus A."
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(obj):
    # Browser JSON round trips turn integral floats (including zero offsets) into integers.
    def canonical(value):
        if isinstance(value, dict):
            return {k: canonical(v) for k, v in value.items()}
        if isinstance(value, list):
            return [canonical(v) for v in value]
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value
    return sha256(json.dumps(canonical(obj), sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def number(x):
    v = float(x)
    check(math.isfinite(v) and abs(v) <= 1e6, "Use finite readings within range.")
    return v


def template(plan):
    out = StringIO()
    writer = csv.writer(out)
    writer.writerow(["pair", "design", *CHANNELS[plan["study"]], "failure"])
    for i, order in enumerate(plan["order"], 1):
        for design in order:
            writer.writerow([i, design]+[""]*5)
    return out.getvalue()


def register(data, prior=None):
    name = data["study"]
    check(name in CHANNELS, "Unknown study.")
    for key in ("team", "setup", "condition"):
        check(isinstance(data[key], str) and 0 < len(data[key].strip()) <= 1500, "Complete "+key)
    now = datetime.now(timezone.utc)
    sensors = {}
    for key in CHANNELS[name]:
        s = data["sensors"][key]
        check(s["id"].strip() and s["reference"].strip(), "Record instrument and reference for "+key)
        check(date.fromisoformat(s["date"]) <= now.date(), "Calibration date is in the future.")
        bound = number(s["bound"])
        check(bound > 0, "Supply positive absolute error bounds.")
        sensors[key] = dict(id=s["id"], reference=s["reference"], date=s["date"],
                            offset=number(s["offset"]), bound=bound)
    protocol = PROTOCOL[name]
    model = evaluate(name, protocol)[0][0]
    orders = ["AB", "BA"]*3
    secrets.SystemRandom().shuffle(orders)
    p = dict(version=1, study=name, team=data["team"].strip(), setup=data["setup"],
             condition=data["condition"].strip(), registered=now.isoformat(), id=secrets.token_hex(12),
             protocol=protocol, method=METHOD[name], sensors=sensors, order=orders,
             prediction=model["gain"], threshold=protocol["threshold"], training=None)
    if prior:
        old = prior["plan"]
        check(old["training"] is None and old["study"] == name and old["condition"] == p["condition"],
              "Choose a first-run record with the same study and target condition.")
        verify(prior)
        result = prior["result"]
        check(result["valid"] == 6, "Calibration needs six complete pairs.")
        p["training"] = dict(record=digest(prior), team=old["team"], correction=result["observed"]-p["prediction"],
                             readings=result["readings"])
    return dict(plan=p, fingerprint=digest(p), csv=template(p))


def score(name, values):
    def ratio(a, b):
        check(a[0] >= 0 and b[0] > 0, "Error bounds cross a physical limit. Document an invalid trial in failure.")
        return a[0]/b[2], a[1]/b[1], a[2]/b[0]
    a, b, c, d = values
    if name == "thermal":
        check(d[1] >= 0, "Check airflow.")
        return ratio(c, [a[i]-b[2-i] for i in range(3)])
    check(a[1] <= b[1], "Collected mass exceeds input. Check tare or record failure.")
    return ratio(a, b)


def resume(record):
    p = record["plan"]
    name = p["study"]
    check(digest(p) == record["fingerprint"] and p["version"] == 1 and p["protocol"] == PROTOCOL[name],
          "Plan changed or unsupported.")
    check(sorted(p["order"]) == ["AB"]*3+["BA"]*3, "Invalid trial order.")
    check(p["prediction"] == evaluate(name, PROTOCOL[name])[0][0]["gain"]
          and p["threshold"] == PROTOCOL[name]["threshold"] and p["method"] == METHOD[name],
          "Model prediction or method differs.")
    for key in CHANNELS[name]:
        s = p["sensors"][key]
        check(number(s["bound"]) > 0 and number(s["offset"]) == s["offset"], "Invalid calibration.")
    return dict(plan=p, fingerprint=record["fingerprint"], csv=template(p))


def analyze(record, raw, notes):
    p = resume(record)["plan"]
    name = p["study"]
    check(isinstance(notes, str) and len(notes) <= 3000, "Limit observations to 3000 characters.")
    check(isinstance(raw, str) and len(raw) <= 30000, "Use a CSV up to 30,000 characters.")
    rows = list(csv.reader(StringIO(raw.lstrip("\ufeff")), strict=True))
    expected = list(csv.reader(StringIO(template(p))))
    check(len(rows) == 13 and rows[0] == expected[0], "Use the plan header and all 12 rows.")
    pairs, failures, readings = [], [], []
    for i in range(1, 13, 2):
        pair = {}
        for j in (i, i+1):
            r = rows[j]
            check(len(r) == 7 and r[:2] == expected[j][:2], f"Check row {j+1} and registered order.")
            if r[-1].strip():
                failures.append(dict(pair=r[0], design=r[1], reason=r[-1]))
                continue
            values = []
            for key, value in zip(CHANNELS[name], r[2:6]):
                sensor = p["sensors"][key]
                x = number(value)+sensor["offset"]
                u = sensor["bound"]
                values.append([x-u, x, x+u])
            readings.append([r[0], r[1], *map(float, r[2:6])])
            pair[r[1]] = (score(name, values), values)
        if len(pair) != 2:
            continue
        (a, av), (b, bv) = pair["A"], pair["B"]
        # Match exposure and environmental conditions before comparing responses.
        limits = {1: .02*av[1][1], 2: 2, 3: 1} if name == "water" else {1: 2, 2: .02*av[2][1], 3: .1}
        mismatch = [CHANNELS[name][k] for k, limit in limits.items() if abs(av[k][1]-bv[k][1]) > limit+1e-10]
        if mismatch:
            failures.append(dict(pair=str((i+1)//2), design="AB", reason="Unmatched "+", ".join(mismatch)))
            continue
        check(name != "thermal" or a[0] > 0, "Baseline power must exceed its error bound.")
        gains = [b[k]/a[2-k]-1 if name == "thermal" else b[k]-a[2-k] for k in range(3)]
        pairs.append(dict(pair=(i+1)//2, baseline=a[1], candidate=b[1], gain=gains[1], bounds=[gains[0], gains[2]]))
    fingerprint = digest(sorted(readings))
    fit = p["training"]
    check(not fit or fingerprint != fit["readings"], "Training readings cannot serve as replication.")
    result = dict(valid=len(pairs), pairs=pairs, failures=failures, readings=fingerprint,
                  decision="Incomplete experiment", prediction=p["prediction"])
    if pairs:
        gains = [v["gain"] for v in pairs]
        obs = mean(gains)
        low, high = [mean(v["bounds"][k] for v in pairs) for k in (0, 1)]
        result.update(observed=obs, bounds=[low, high], residual=obs-p["prediction"],
                      pairSD=stdev(gains) if len(gains)>1 else None)
        if len(pairs) == 6:
            result["decision"] = ("Above or at threshold" if low >= p["threshold"] else
                                  "Below threshold" if high < p["threshold"] else "Unresolved within measurement bounds")
            if fit:
                adjusted = p["prediction"]+fit["correction"]
                result.update(adjusted=adjusted, adjustedResidual=obs-adjusted,
                              improved=abs(obs-adjusted)<abs(result["residual"]),
                              differentTeam=p["team"].casefold()!=fit["team"].casefold())
    body = dict(plan=p, fingerprint=record["fingerprint"], csv=raw, notes=notes, result=result)
    return dict(**body, checksum=digest(body))


def verify(record):
    check(analyze(record, record["csv"], record["notes"]) == record, "Evidence replay differs.")
    return record["result"]


def request(data):
    if data["action"] == "resume":
        return resume(data["record"])
    if data["action"] == "register":
        return register(data, data.get("prior"))
    if data["action"] == "verify":
        return verify(data["record"])
    check(data["action"] == "analyze", "Unknown operation.")
    return analyze(data["record"], data["csv"], data["notes"])


if __name__ == "__main__":
    print(json.dumps(verify(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
