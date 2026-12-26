"""Convert local paired observations to portable project inputs."""
import csv
from io import StringIO
import re

from qwxrk import decode, encode, require
from replication import observations, number


def export_pairs(inputs, format="csv"):
    """Serialize validated paired observations. Record the unit separately."""
    pairs = inputs["pairs"]
    observations(pairs)
    if format == "json":
        return encode(pairs).decode("utf8")
    require(format == "csv", "Choose csv or json.")
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["site","pair","A","B"])
    for site,pair,a,b in pairs:
        require(not site.startswith(("=","+","-","@")) and not pair.startswith(("=","+","-","@")),
                "Use JSON for IDs beginning with spreadsheet formula characters.")
        writer.writerow([site,pair,a,b])
    return stream.getvalue()


KEYS = ("site", "pair", "a", "b")


def select_columns(labels, mapping, headers_only):
    folded = [label.lower() for label in labels]
    require(4 <= len(labels) <= 256 and all(label.strip() for label in labels)
            and len(set(folded)) == len(labels), "Use 4-256 unique, nonempty column names.")
    if headers_only:
        return labels
    if mapping is None:
        require(sorted(folded) == sorted(KEYS), "Choose Map columns or use site,pair,A,B.")
        return [labels[folded.index(key)] for key in KEYS]
    require(isinstance(mapping, list) and len(mapping) == 4
            and all(isinstance(k, str) and k in labels for k in mapping)
            and len(set(mapping)) == 4, "Choose four different columns.")
    return mapping


def read_rows(payload):
    text = payload["text"].removeprefix("\ufeff")
    mapping = payload.get("columns")
    headers_only = payload.get("headers_only") is True
    if payload["format"] == "json":
        rows = decode(text)
        require(isinstance(rows, list) and 1 <= len(rows) <= 5000, "Use a JSON array of 1-5,000 records.")
        if mapping is not None or headers_only:
            require(isinstance(rows[0], dict), "Map JSON objects only. For positional rows use site, pair, A, B in order.")
            labels = select_columns(list(rows[0]), mapping, headers_only)
            if headers_only:
                return labels
            for i, row in enumerate(rows, 1):
                require(isinstance(row, dict) and all(k in row for k in labels),
                        f"Record {i} needs all four mapped fields.")
                require(len({k.lower() for k in row}) == len(row),
                        f"Record {i} contains ambiguous field names.")
                rows[i-1] = [row[k] for k in labels]
        return rows

    reader = csv.reader(StringIO(text, newline=""), strict=True,
                        delimiter="\t" if payload["format"] == "tsv" else ",")
    try:
        labels = [s.strip() for s in next(reader, [])]
        selected = select_columns(labels, mapping, headers_only)
        if headers_only:
            return selected
        indices = [labels.index(k) for k in selected]
        rows = []
        for row in reader:
            if not row:
                continue
            require(len(row) == len(labels), f"Expected {len(labels)} fields at line {reader.line_num}.")
            rows.append([row[j] for j in indices])
            require(len(rows) <= 5000, "Maximum 5,000 pairs.")
        return rows
    except csv.Error as exc:
        raise ValueError("Invalid quoting or field length.") from exc


def measurement(value, label, delimited):
    if delimited and re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", value.strip()):
        value = float(value)
    require(number(value), f"Check measurement {label}. Supply a finite number from -1e100 to 1e100.")
    return value


def parse(payload):
    require(isinstance(payload, dict) and payload.get("format") in ("csv", "tsv", "json")
            and isinstance(payload.get("text"), str), "Choose a CSV, TSV or JSON dataset.")
    rows = read_rows(payload)
    if payload.get("headers_only") is True:
        return dict(headers=rows)
    pairs, issues, seen = [], [], {}
    delimited = payload["format"] != "json"
    for i, row in enumerate(rows, 1):
        try:
            if isinstance(row, dict):
                fields = {k.lower(): v for k, v in row.items()}
                require(len(row) == 4 and set(fields) == set(KEYS), "Use site, pair, A and B or map columns.")
                row = [fields[k] for k in KEYS]
            require(isinstance(row, list) and len(row) == 4, "Expected four fields.")
            site, pair, a, b = row
            if type(pair) is int:
                pair = str(pair)
            require(isinstance(site, str) and isinstance(pair, str), "Check the site and pair ID.")
            previous = seen.setdefault((site, pair), i)
            require(previous == i, f"Records {previous} and {i} repeat the same site and pair ID.")
            values = [site, pair, measurement(a, "A", delimited), measurement(b, "B", delimited)]
            observations([values])
            pairs.append(values)
        except ValueError as exc:
            issues.append(f"Record {i}: {exc}")
    if issues:
        raise ValueError("\n".join([f"Fix {len(issues)} record(s) before importing. No rows imported.", *issues[:8]]))
    observations(pairs)
    encode(pairs)
    return dict(pairs=pairs)
