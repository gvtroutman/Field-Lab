"""Descriptive paired-trial analysis, separate from the versioned replay result."""
from collections import defaultdict
from html import escape
from math import fsum, isfinite, sqrt
from statistics import stdev


def estimate(values):
    from scipy.special import stdtrit
    n = len(values)
    mean = fsum(values) / n
    sd = stdev(values) if n > 1 else None
    bounds = None
    if sd:
        width = float(stdtrit(n-1, .975)) * sd / sqrt(n)
        if width and mean-width < mean+width:
            bounds = [mean-width, mean+width]
    return dict(n=n, mean=mean, sd=sd, ci95=bounds)


def summarize(inputs):
    groups = defaultdict(list)
    changes = []
    for site, _, a, b in inputs["pairs"]:
        groups[site].append(b-a)
        changes.append(b-a)
    pairs = estimate(changes)
    sites = estimate([fsum(group)/len(group) for group in groups.values()])
    dz = pairs["mean"]/pairs["sd"] if pairs["sd"] else None
    omitted = []
    if len(groups) > 1:
        for site, group in groups.items():
            # Sum remaining observations directly to avoid cancellation on subtraction.
            mean = fsum(v for name, values in groups.items() if name != site
                        for v in values) / (len(changes)-len(group))
            omitted.append(dict(site=site, removed=len(group), mean=mean,
                                direction=sign(mean) != sign(pairs["mean"])))
        omitted.sort(key=lambda row: -abs(row["mean"]-pairs["mean"]))
    return dict(format="qwxrk-paired-analysis/1", unit=inputs["unit"], pairs=pairs,
                sites=sites, dz=dz if dz is not None and isfinite(dz) else None,
                leave_one_site_out=omitted)


def sign(value):
    return (value > 0) - (value < 0)


def number(value):
    return f"{value:.6g}"


def interval(row):
    if row["ci95"] is None:
        if row["n"] < 2:
            return "CI unavailable (one observation)"
        return "CI unavailable (no measurable spread)"
    lo, hi = row["ci95"]
    return f"95% CI [{number(lo)}, {number(hi)}]"


def report(stats):
    """Return the same escaped HTML and plain-text interpretation for desk and notebook."""
    estimates = [("Every pair equally", stats["pairs"]), ("Every site equally", stats["sites"])]
    values = [0]
    for _, row in estimates:
        values.extend(row["ci95"] or [row["mean"]])
    low, high = min(values), max(values)
    if high == low:
        low, high = -1, 1

    def x(v):
        return 12 + 456 * ((v-low)/(high-low))

    title = "Mean change · B − A (" + stats["unit"] + ")"
    lines = [title]
    html = ['<section class="paired-report" style="border:1px solid #8887;border-radius:14px;'
            'padding:16px;margin:14px 0;overflow-wrap:anywhere;line-height:1.5">',
            f'<strong>{escape(title)}</strong>']
    for label, row in estimates:
        text = f'{label} · n = {row["n"]} · {number(row["mean"])} · {interval(row)}'
        lines.append(text)
        html.append(f'<div style="margin-top:12px">{escape(text)}</div>')
        html.append('<svg aria-hidden="true" viewBox="0 0 480 32" style="width:100%;display:block">'
                    '<path d="M12 16H468" stroke="currentColor" opacity=".25"/>'
                    f'<path d="M{x(0)} 0V32" stroke="currentColor" stroke-dasharray="4 3"/>')
        if row["ci95"]:
            a, b = map(x, row["ci95"])
            html.append(f'<path d="M{a} 9V23M{a} 16H{b}M{b} 9V23" stroke="#9181ed" stroke-width="3"/>')
        html.append(f'<circle cx="{x(row["mean"])}" cy="16" r="6" fill="#159c88" '
                    'stroke="currentColor"/></svg>')
    html.append('<div style="font-size:.9em">● Mean · Capped line = 95% confidence interval · '
                'Dashed line = zero · Shared scale</div>')
    dz = "undefined" if stats["dz"] is None else number(stats["dz"])
    notes = [f"Paired Cohen’s dz = {dz} (mean change divided by the sample SD of changes).",
             "Student’s t intervals assume independent, approximately normal changes or site means respectively. "
             "Repeated pairs within a site can make the pair interval too narrow. Few sites limit inference."]
    if stats["pairs"]["n"] != stats["sites"]["n"]:
        notes.append("The site estimate averages site means, so a larger site gets no extra weight.")
    omissions = stats["leave_one_site_out"]
    if omissions:
        count = sum(r["direction"] for r in omissions)
        first = omissions[0]
        notes.append(f"Leaving out one site changes the sign of the pair mean in {count} of "
                     f"{len(omissions)} checks, counting moves to or from zero. "
                     f"Without {first['site']}, the mean is {number(first['mean'])} {stats['unit']}.")
    else:
        notes.append("Only one site. Removing it would leave no observations.")
    lines.extend(notes)
    html.extend(f'<p>{escape(note)}</p>' for note in notes)
    if omissions:
        label = "Pair mean after each omission · largest shifts first"
        lines.append(label)
        html.append(f"<details><summary>{label}</summary><ul>")
        for row in omissions:
            text = (f'Without {row["site"]} ({row["removed"]} removed) → {number(row["mean"])} '
                    + stats["unit"] + (" · sign changed" if row["direction"] else ""))
            lines.append(text)
            html.append(f"<li>{escape(text)}</li>")
        html.append("</ul></details>")
    return "".join(html)+"</section>", "\n".join(lines)
