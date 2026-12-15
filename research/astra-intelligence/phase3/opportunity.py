"""Generate a reversible DEV-only diff against the last Astra II strategy.
No modified solver is installed. All dependencies are fixed Git objects.
"""
from pathlib import Path
import ast
import base64
import difflib
import gzip
import json
import os
import sys
import types
from hashlib import sha256

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(x) for x in (HERE, HERE.parent / "phase2", HERE.parent)]
from pins import MAIN, module, source, verify

R09 = "595e1fd9c7bc6b907eeeef299e569ef410bb7e6a"
M03 = "evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/"
ROOT = HERE.parent / "phase2/astra2"
STRATEGY = "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e"
BOARD = "aa826f34b8a307f5b45361a50b76690a3a000be7"


def ranking():
    raw = source(R09, "evidence/r09/opportunity-loss-20261215/memory-study.gz.b64",
                 "eb013fc2a091845a05ddcaa1d7854419e6cf369a")
    files = json.loads(gzip.decompress(base64.b64decode(b"".join(raw.split()), validate=True)))
    script = files["loss/memory_challenge.py"]
    (fn,) = [t for t in ast.parse(script).body
             if isinstance(t, ast.FunctionDef) and t.name == "ranked_keys"]
    body = ast.get_source_segment(script, fn)
    if sha256(body.encode()).hexdigest() != "251fb14c70ff82cd98d80ef1097aff314294b183e48ca3e7f7a526216521d16c":
        raise ValueError("unexpected reducer")
    return body


def m03():
    root = Path(os.environ.get("HERMES_SRC", "/workspace/scratch/hermes"))
    raw = verify((root / "hermes_cli/kanban_workflow.py").read_bytes(),
                 "8f3ca6badbe5c01bca98f693e0b084ef3deeaf98")
    # Use the exact native workflow in an isolated namespace without starting a CLI.
    if "hermes_cli" not in sys.modules:
        cli = types.ModuleType("hermes_cli")
        cli.__path__ = []
        sys.modules["hermes_cli"] = cli
    sys.modules["hermes_cli"].kanban_workflow = module("hermes_cli.kanban_workflow", raw)
    base = M03 + "late-dependency-dev/"
    return (module("m03_canon", source(MAIN, base + "m03_graph_projection.py",
                                     "839c9cec298bece06bfb1636105ae2ca9c245239")).project_graph,
            source(MAIN, base + "native_tables.sql", "c76b9e8ea1918f02019d02e7715610b46fcd7d5f").decode())


def change(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"source mismatch {before!r}")
    return text.replace(before, after)


def build(ranked, share):
    original = verify((ROOT / "strategy.py").read_bytes(), STRATEGY).decode()
    text = original
    # Carry the two existing M03 replacements verbatim, not the old excerpt.
    delta = source(MAIN, M03 + "s10-residual-deadline-dev/astra-residual-deadlines.patch",
                   "eb428766e40d33d2b05744d40145332c5acc438c").decode().splitlines()[2:]
    for old, new in zip([s[1:] for s in delta if s.startswith("-")],
                        [s[1:] for s in delta if s.startswith("+")], strict=True):
        text = change(text, old, new)
    if ranked:
        lo = text.index("    # Marginal opportunity losses")
        hi = text.index("    return dict(\n        result,", lo)
        text = text[:lo] + "    forced, omitted = ranked_keys(feasible, bit, done, best)\n" + text[hi:]
        for name, flag, value in (("force", "True", "forced"), ("omit", "False", "omitted")):
            text = change(text, f"{name}_cost={{x: loss(b, {flag}) for x, b in bit.items() if not done & b}}",
                          f"{name}_cost={value}")
        text += "\n\n# R09 595e1fd, exact ranked_keys for unique one-hot bits and integer values.\n"
        text += ranking() + "\n"
    if share:
        # States are immutable after enumeration. No observability through the outputs.
        text = change(text, "feasible = {m: s for m, s in states.items() if m & need == need}",
                      "feasible = states if done & need == need else {\n"
                      "        m: s for m, s in states.items() if m & need == need\n    }")
        text = change(text, "optima = {m: s for m, s in feasible.items() if s[1] == best}",
                      "optima = [s for s in feasible.values() if s[1] == best]")
        text = change(text, "min(optima.values())", "min(optima)")
    return original, text


def variant(ranked, share):
    name = f"opportunity_{int(ranked)}{int(share)}"
    if name not in sys.modules:
        package = types.ModuleType(name)
        package.__path__ = []
        sys.modules[name] = package
        package.strategy = module(name + ".strategy", build(ranked, share)[1].encode())
        package.board = module(name + ".board", verify((ROOT / "board.py").read_bytes(), BOARD))
    return sys.modules[name]


def patch(ranked=True, share=True):
    path = "research/astra-intelligence/phase2/astra2/strategy.py"
    a, b = build(ranked, share)
    return "".join(difflib.unified_diff(a.splitlines(True), b.splitlines(True),
                                        "a/" + path, "b/" + path))


if __name__ == "__main__":
    sys.stdout.write(patch())
