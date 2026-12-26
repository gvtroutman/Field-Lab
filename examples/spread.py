"""Small trusted plugin. Pass this file explicitly with --plugin."""
from math import isfinite

from qwxrk import Plugin


def spread(inputs):
    values = inputs.get("values")
    if (set(inputs) != {"values"} or type(values) is not list or not 2 <= len(values) <= 1000
            or not all(type(v) in (int, float) and abs(v) <= 1e12 and isfinite(v) for v in values)):
        raise ValueError("Supply 2-1000 readings between -1e12 and 1e12.")
    return {"range": max(values) - min(values), "count": len(values)}


def register(registry):
    registry.register(Plugin(
        "spread@1", "Subtract the minimum reading from the maximum.",
        "Python standard library. Up to 1000 readings.",
        dict(question="How far apart are the highest and lowest readings?",
             hypothesis="The readings span less than five degrees.",
             sources="Synthetic temperatures in degrees Celsius.",
             inputs={"values": [18, 19.5, 21]}),
        spread))
