"""Local, summary-only publication exports for a single recorded paired trial."""
from hashlib import sha256
from html import escape
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from beta_check import VERSION
from paired_stats import summarize, number
from qwxrk import encode, paired, require

URL = "https://github.com/gvtroutman/Field-Lab"
COLORS = {"teal": "#106c60", "blue": "#2459a5", "mono": "#202020"}


def latest(entries):
    return next((e for e in reversed(entries) if "project" in e), None)


def eligible(entry):
    return bool(entry and entry["kind"] in ("computed", "match")
                and entry["project"]["plugin"] == "paired@1")


def figure(stats, color, png=None):
    """Draw the same two interval estimates on a common axis for both formats."""
    rows = [("Equal pairs", stats["pairs"]), ("Equal sites", stats["sites"])]
    values = [0] + [x for _, r in rows for x in (r["ci95"] or [r["mean"]])]
    hi = max(map(abs, values)) or 1
    lo = -hi

    def x(v):
        return 163 + 422*((v-lo)/(hi-lo))

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="650" height="190" viewBox="0 0 650 190">',
           '<title>Mean B minus A with 95% t intervals</title><rect width="650" height="190" fill="white"/>']
    if png:
        from manuscript_render import Image, ImageDraw, ImageFont, font_path
        im = Image.new("RGB", (2600, 760), "white")
        draw = ImageDraw.Draw(im)
        font = ImageFont.truetype(font_path(), 60)

    def line(a,b,c,d,ink,width=1):
        svg.append(f'<path d="M{a} {b}L{c} {d}" stroke="{ink}" stroke-width="{width}"/>')
        if png:
            draw.line((4*a,4*b,4*c,4*d), fill=ink, width=4*width)

    def label(a,b,text,center=False):
        anchor = "middle" if center else "start"
        svg.append(f'<text x="{a}" y="{b}" font-family="serif" font-size="15" text-anchor="{anchor}">{escape(text)}</text>')
        if png:
            draw.text((4*a,4*b),text,fill="#171717",font=font,anchor="ms" if center else "ls")

    label(12,19,"B minus A")
    label(x(0),19,"Zero",True)
    for y in range(24,140,6):
        line(x(0),y,x(0),y+3,"#666666")
    for y,(title,r) in zip((52,112),rows):
        label(12,y-2,title)
        label(12,y+17,f'n = {r["n"]}')
        line(163,y,585,y,"#ced4da")
        if r["ci95"]:
            a,b = map(x,r["ci95"])
            line(a,y,b,y,color,3)
            for end in (a,b):
                line(end,y-9,end,y+9,color,2)
        mid = x(r["mean"])
        svg.append(f'<circle cx="{mid}" cy="{y}" r="6" fill="{color}"/>')
        if png:
            draw.ellipse((4*mid-24,4*y-24,4*mid+24,4*y+24),fill=color)
    for i in range(5):
        label(163+i*105.5,158,f"{lo+(hi-lo)*i/4:.3g}",True)
    label(374,182,stats["unit"],True)
    if png:
        im.save(png,dpi=(400,400))
    return "".join(svg)+"</svg>"


def build(entries, options):
    require(options.get("version") == len(entries), "Notebook changed. Resume it and review the latest run.")
    entry = latest(entries)
    require(eligible(entry), "Record a successful paired calculation or matching replay first.")
    p = entry["project"]
    require(encode(paired(p["inputs"])) == encode(p["expected"]), "Recorded summary differs. Replay before export.")
    palette = options.get("palette","teal")
    require(isinstance(palette,str) and palette in COLORS, "Choose a figure color.")
    color = COLORS[palette]

    def field(key, limit):
        value = options.get(key,"")
        require(isinstance(value,str) and len(value)<=limit, "Check "+key+" length.")
        return " ".join(value.split())

    title = field("title",180) or "Paired measurement comparison"
    author = field("author",200)
    source = field("source",2000)
    require(source, "Enter a data citation or describe the data origin and reuse terms.")
    s = summarize(p["inputs"])
    unit = s["unit"]
    fingerprint = sha256(encode(p)).hexdigest()
    rows = [("Pair-weighted",s["pairs"]),("Site-weighted",s["sites"])]
    dz = number(s["dz"]) if s["dz"] is not None else "undefined"
    omitted = s["leave_one_site_out"]
    sensitivity = "Only one site was available for analysis."
    if omitted:
        means = [r["mean"] for r in omitted]
        count = sum(r["direction"] for r in omitted)
        sensitivity = (f"Omitting each site in turn gave pair means from {number(min(means))} to "
                       f"{number(max(means))} {unit}. The sign changed in {count} of {len(means)} checks, "
                       "including moves to or from zero.")
    software = f"qwxrk lab contributors. qwxrk lab (local build based on {VERSION}). {URL}"
    caption = ("Figure 1. Mean changes (dots) and 95% confidence intervals (capped lines). "
               "The dashed line marks zero. A dot alone indicates an unavailable interval.")
    body = [("title",title)]
    if author:
        body.append(("p",author))
    sites = "site" if s["sites"]["n"] == 1 else "sites"
    body += [("h","Research question"),("p",p["question"]),("p","Prediction: "+p["hypothesis"]),
             ("h","Methods"),("p",f'We calculated B minus A for {s["pairs"]["n"]} matched pairs from '
             f'{s["sites"]["n"]} {sites}. We averaged all changes, then gave each site mean equal weight. '
             "Two-sided 95% Student’s t intervals use the sample standard deviation divided by the square root "
             "of the observation count and n − 1 degrees of freedom. We omitted intervals for single observations "
             "or zero spread. Paired Cohen’s dz divides mean change by the sample standard deviation of changes."),
             ("h","Results")]
    for label,r in rows:
        bounds = r["ci95"]
        ci = f"95% CI [{bounds[0]:.4g}, {bounds[1]:.4g}]" if bounds else "CI unavailable"
        body.append(("p",f'{label} mean: {number(r["mean"])} {unit} · {ci}.'))
    body += [("p","Paired Cohen’s dz: "+dz+"."),("paired_plot",None),("small",caption),
             ("h","Sensitivity and limitations"),("p",sensitivity+" Intervals assume independent, approximately "
              "normal observations at each level. Within-site dependence can narrow the pair interval. "
              "Few sites limit inference. These comparisons cannot establish causation."),
             ("h","Data and software"),("p",source),("small",software)]
    require(all(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]",v) for _,v in body if v),
            "Remove control characters from manuscript text.")
    def markdown(kind, text):
        if kind == "paired_plot":
            return "![Mean differences and confidence intervals](figure-1.svg)"
        safe = re.sub(r'([\\\x60*_\[\]<>#|!~$])',r'\\\1',text)
        return {"title":"# ", "h":"## "}.get(kind,"")+safe

    files = {"manuscript.md":("DRAFT · For review\n\n"+"\n\n".join(markdown(*v) for v in body)).encode(),
             "figure-1.svg":figure(s,color).encode(),
             "software.bib":("@misc{qwxrklab,\n  author = {{qwxrk lab contributors}},\n"
                 "  title = {{qwxrk lab}},\n  note = {Local build based on "+VERSION+"},\n"
                 "  howpublished = {"+URL+"}\n}\n").encode()}
    if options.get("office") is True:
        try:
            import manuscript_render
        except ImportError as exc:
            raise ValueError("Install requirements-manuscript.txt in the coordinator environment or clear Word and PDF.") from exc
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            figure(s,color,folder/"figure-1.png")
            manuscript_render.render(folder,[body],[],dict(snapshot=fingerprint,nomination=False),documents_only=True)
            for name in ("manuscript.docx","manuscript.pdf","figure-1.png"):
                files[name]=(folder/name).read_bytes()
    audit = dict(format="qwxrk-paired-draft/1", project_sha256=fingerprint, revision=p["revision"],
                 software_base=VERSION, plugin=p["plugin"], palette=palette, pairs=s["pairs"],sites=s["sites"],
                 dz=s["dz"], files={k:sha256(v).hexdigest() for k,v in files.items()})
    files["provenance.json"]=json.dumps(audit,indent=2,allow_nan=False).encode()
    output=BytesIO()
    with ZipFile(output,"w",ZIP_DEFLATED) as archive:
        for name,data in files.items():
            archive.writestr(name,data)
    return output.getvalue()
