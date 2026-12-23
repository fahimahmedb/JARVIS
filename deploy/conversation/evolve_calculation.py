"""One-shot operator job, installed root as cwd. Only a fixed audited AST can leave staging."""

import ast, difflib, hashlib, json, os, sys
from pathlib import Path
import chat


def candidate(expr):
    if len(expr) > 120 or not expr.isascii():
        raise ValueError("length or alphabet")
    tree = ast.parse(expr.strip(), mode="eval")
    for cond in ("len(args) == 1", "1 == len(args)"):
        target = ast.parse(f'args[0].split(",") if {cond} else args', mode="eval")
        if ast.dump(tree) == ast.dump(target):
            return ast.unparse(tree.body)
    # Also handle the reviewed inverse condition under the /calcul guard.
    alternative = ast.parse(
        "args if len(args) != 1 or cmd != '/calcul' else str(args[0]).split(',')",
        mode="eval",
    )
    if ast.dump(tree) == ast.dump(alternative):
        return ast.unparse(tree.body)
    raise ValueError("AST refused")


def propose(out):
    base = Path(chat.__file__).parent / "learning.py"
    source = base.read_text()
    before = '            if cmd == "/calcul" and len(args) == 2:'
    if source.count(before) != 1:
        raise ValueError("unexpected revision")
    out.mkdir(mode=0o700)
    with chat.tx() as db:
        epoch = chat.policy(db)["epoch"]
        if db.execute(
            "SELECT 1 FROM turns WHERE status IN ('queued','running')"
        ).fetchone():
            raise ValueError("busy")
        if db.execute(
            "SELECT 1 FROM trials WHERE status IN ('queued','building','testing','staging')"
        ).fetchone():
            raise ValueError("busy")
    prompt = (
        """You maintain JARVIS learning.py. Before the line below normalize args, a list of strings, only for /calcul. Return a Python conditional expression (not an assignment) using len(args) == 1 and split on ASCII comma for that single token. Otherwise keep args unchanged. For example input ['3,4'] should become ['3','4']. Only use args as the variable. Use args at index zero and str.split with one comma argument for the true branch, no list comprehension, no strip, no other conditions. Output expression in Python syntax A if CONDITION else B. Return JSON with field expression only. Current line:
"""
        + before
    )
    answer, usage, identity = chat.generate(
        [dict(role="user", content=prompt)],
        response_schema={
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
    )
    if (
        identity.get("model_evidence") != "local_peer_and_mapped_file"
        or identity["model"] != chat.MODEL
    ):
        raise ValueError("unverified")
    (out / "raw.json").write_text(answer)
    expr = candidate(json.loads(answer)["expression"])
    after = source.replace(
        before,
        '            if cmd == "/calcul":\n                args = '
        + expr
        + "\n"
        + before,
    )
    diff = "".join(
        difflib.unified_diff(
            source.splitlines(True),
            after.splitlines(True),
            fromfile="a/deploy/conversation/learning.py",
            tofile="b/deploy/conversation/learning.py",
        )
    )
    with chat.tx() as db:
        if chat.policy(db)["epoch"] != epoch or base.read_text() != source:
            raise ValueError("stale")
        (out / "change.patch").write_text(diff)
        sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
        report = dict(
            expression=expr,
            model=identity["model"],
            evidence=identity["model_evidence"],
            tokens=usage.get("total_tokens"),
            base=sha(source),
            candidate=sha(after),
        )
        (out / "report.json").write_text(json.dumps(report))
        print(json.dumps(report))


if __name__ == "__main__":
    os.umask(0o077)
    propose(Path("lab-v9/proposal2"))
