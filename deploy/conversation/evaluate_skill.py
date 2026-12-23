"""Independent, one-shot qualification process. Only JSON data crosses the boundary."""

import hashlib
import json
from pathlib import Path
import resource
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skills_runtime as runtime
import revision


def compare(plan, baseline):
    # Score the answer field alone against controller-held Git text, never the surrounding UI.
    docs = runtime.frozen_docs("M05")
    _, _, observed, remaining, _ = [
        s.strip() for s in docs[1]["text"].splitlines()[0].split("|")
    ]
    _, _, _, criterion, _ = [
        s.strip() for s in docs[0]["text"].splitlines()[0].split("|")
    ]
    expected = [remaining]
    if plan["target"] != "suite":
        expected.append(observed)
    if plan["target"] == "preuves":
        expected.append(criterion)

    def score(answer):
        return sum(text in answer for text in expected)

    candidate = runtime.run(plan, "M05", docs)
    if score(candidate) != len(expected) or not baseline.strip():
        raise ValueError("Champs non fidèles")
    return dict(
        reference_fields=score(baseline),
        candidate_fields=score(candidate),
        expected_fields=len(expected),
        reference_calls=1,
        candidate_calls=0,
        reference_digest=hashlib.sha256(baseline.encode()).hexdigest(),
        candidate_digest=hashlib.sha256(candidate.encode()).hexdigest(),
    )


def evaluate(plan, baseline):
    runtime.validate(plan)
    target = plan["target"]
    # Fixed acceptance criteria are independent of the model's choice of block order.
    checks = {
        "bilan": ("Acquis — ", "À établir — ", "Prochaine action — "),
        "suite": ("Prochaine action — ", "À établir — "),
        "preuves": ("Critère — ", "Acquis — ", "À établir — "),
    }[target]
    positives = negatives = 0
    for i in range(1, 7):
        role = f"M{i:02}"
        a, b, c = [secrets.token_hex(10) for _ in range(3)]
        docs = [
            {
                "name": "ROADMAP.md@" + revision.REVISION,
                "text": f"| {role} | Objectif | {c} |",
            },
            {
                "name": "evidence/oracle/conversation-2026-12-23/README.md@"
                + revision.REVISION,
                "text": f"| {role} | {a} | {b} |",
            },
        ]
        out = runtime.render(plan, role, docs)
        lines = out.split("\n\n")
        if len(lines) != len(checks) + 1 or any(
            sum(s.startswith(k) for s in lines) != 1 for k in checks
        ):
            raise ValueError("rubriques")
        if target != "suite" and f"Acquis — {a} [2]" not in lines:
            raise ValueError("acquis")
        if f"À établir — {b} [2]" not in lines:
            raise ValueError("reste")
        if target == "preuves" and f"Critère — {c} [1]" not in lines:
            raise ValueError("critère")
        if target != "preuves" and not any(
            s.startswith("Prochaine action — ") and s.endswith(" [2]") for s in lines
        ):
            raise ValueError("action")
        if not any(
            s.startswith(f"{role} · Révision {revision.REVISION[:7]}")
            and "[1]" in s
            and "[2]" in s
            for s in lines
        ):
            raise ValueError("source")
        positives += 1
        for change in (
            {"name": "other"},
            {"text": ""},
            {"text": f"| M00 | {a} | {b} |"},
            {"text": f"| {role} | {a} | {a} |"},
        ):
            try:
                runtime.render(plan, role, [docs[0], {**docs[1], **change}])
            except runtime.Invalid:
                negatives += 1
            else:
                raise ValueError("échec de refus")
    return {
        "comparison": compare(plan, baseline),
        "valid": positives,
        "refused": negatives,
        "candidate": runtime.fingerprint(plan),
        "version": runtime.release_id(),
        "judge": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_AS, (128 * 1024 * 1024,) * 2)
    request = json.loads(sys.stdin.buffer.read(32768))
    print(runtime.encode(evaluate(request["plan"], request["baseline"])))
