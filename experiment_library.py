"""Curated, local project files. Names are maintained here, never supplied by a client."""
from pathlib import Path
import qwxrk

ROOT = Path(__file__).resolve().parent
COLLECTIONS = {
    "Field trials": ("paired", "lake-only", "paired-null", "paired-outlier"),
    "Water collection": ("rain","rain-low","rain-high","water","water-retest","catchment"),
    "Astronomy": ("transit","transit-narrow","transit-wide","sector","forecast","holdout"),
    "Geometry": ("grid","grid-line","grid-solved","cubes","cube-control"),
    "Thermal engineering": ("ribs",),
}


def catalog():
    for group,names in COLLECTIONS.items():
        for name in names:
            path = "examples/"+name+".qwxrk"
            project = qwxrk.decode((ROOT/path).read_bytes())
            qwxrk.validate(project)
            yield dict(group=group,path=path,question=project["question"],
                       plugin=project["plugin"],file=qwxrk.encode(project).decode())
