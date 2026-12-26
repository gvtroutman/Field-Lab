"""Offline beta checks. Print only predefined diagnostics, never project contents."""
import json
from pathlib import Path
import platform
import sys

VERSION = "0.7.0-beta.9"
ROOT = Path(__file__).resolve().parent
EXAMPLES = ("rain", "grid", "transit", "cubes", "water", "water-retest")


def check():
    checks = {}
    try:
        import qwxrk
        registry = qwxrk.builtins()
    except Exception as exc:
        checks["startup"] = type(exc).__name__
    else:
        for name in EXAMPLES:
            try:
                p = qwxrk.decode((ROOT/"examples"/(name+".qwxrk")).read_bytes())
                checks[name] = registry.process(p, True)["status"]
            except Exception as exc:
                checks[name] = type(exc).__name__
        try:
            p = registry.plugins["grid@1"].template()
            p["expected"] = {"points": -1}
            checks["discrepancy"] = ("detected" if registry.process(p, True)["status"] == "mismatch"
                                     else "missed")
        except Exception as exc:
            checks["discrepancy"] = type(exc).__name__
    passed = checks == {**dict.fromkeys(EXAMPLES, "match"), "discrepancy":"detected"}
    return dict(format="qwxrk-beta-check/1", version=VERSION, system=platform.system(),
                python=platform.python_version(), checks=checks, passed=passed)


if __name__ == "__main__":
    result = check()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["passed"] else 1)
