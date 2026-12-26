"""Check a Research ZIP locally using the standard library. Never execute archive content."""
from hashlib import sha256
import json
from statistics import fmean
from zipfile import BadZipFile, ZipFile


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify(path):
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        check(len(names) == len(archive.infolist()), "Duplicate archive entry")
        check(sum(i.file_size for i in archive.infolist()) <= 128*1024*1024, "ZIP exceeds 128 MiB expanded")
        check("checksums.json" in names, "Missing checksums. Export again with the updated lab.")
        hashes = json.loads(archive.read("checksums.json"))
        check(set(hashes) == names - {"checksums.json"}, "File list differs")
        for name in hashes:
            check(sha256(archive.read(name)).hexdigest() == hashes[name], "Changed file: "+name)
        notebook = json.loads(archive.read("entries.json"))
        check(notebook["format"] == "qwxrk-notebook/1", "Unknown notebook format")
        results = []
        for i, entry in enumerate(notebook["entries"], 1):
            p = entry.get("project")
            if not p or p["plugin"] != "paired@1":
                continue
            check(p == json.loads(archive.read(f"projects/{i:04}.qwxrk")), f"Snapshot differs at {i}")
            if entry["kind"] == "failed":
                results.append(f"{i}: failed run preserved, no calculation checked")
                continue
            inputs = p["inputs"]
            rows = json.loads(archive.read(f"data/{i:04}.json"))
            check(rows == inputs["pairs"], f"Data differs at {i}")
            changes = [b-a for site, pair, a, b in rows]
            summary = dict(unit=inputs["unit"], pairs=len(rows), mean_change=fmean(changes),
                           higher=sum(x>0 for x in changes), lower=sum(x<0 for x in changes),
                           tied=changes.count(0))
            expected = p["expected"]
            check(entry["kind"] in ("computed","match") and summary == expected,
                  f"Entry {i}: paired result differs or recorded replay mismatch")
            results.append(f"{i}: {len(rows)} pairs, mean B minus A = {summary['mean_change']:.10g} {inputs['unit']}")
        return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    try:
        lines = verify(parser.parse_args().archive)
    except (OSError, BadZipFile, KeyError, TypeError, ValueError, RuntimeError, ArithmeticError) as exc:
        raise SystemExit(f"Check stopped: {exc}")
    print("File checksums matched. Only paired calculations are checked.")
    print("\n".join(lines) if lines else "No paired experiments found.")
