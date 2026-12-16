"""Reuse the unchanged III WAL profiles, rotating full source implementations."""
from pathlib import Path
from unittest.mock import patch
import json
import platform
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
import fast_portfolio
from cost_loss import profile

MODES={"00":"original","01":"ranked","11":"always","10":"hybrid"}


def bench():
    for path,pin in (("late-dependency-dev/m03_graph_projection.py",
                      "839c9cec298bece06bfb1636105ae2ca9c245239"),
                     ("late-dependency-dev/native_tables.sql",
                      "c76b9e8ea1918f02019d02e7715610b46fcd7d5f")):
        lab.source(lab.CANON,lab.M03_DIR+path,pin)
    def get(x,y):
        return fast_portfolio.variant(MODES[f"{int(x)}{int(y)}"])
    with patch("cost_loss.variant",get):
        records=[profile(p) for p in ("tiny","chain","dense","ties","required")]
    return dict(python=platform.python_version(),arch=platform.machine(),synthetic=True,
                modes=MODES,profiles=records)


if __name__=="__main__":
    print(json.dumps(bench(),indent=2))
