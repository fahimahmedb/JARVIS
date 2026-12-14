# ruff: noqa: E402
"""Integration tests in an isolated pinned source tree. No git fetch."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(HERE.parent)]
from replay import verified_copy, blob, LOG, SCRIPTS
from astra2.evidence import exposure, visibility
from astra2.domain import interpret
from astra2.strategy import require
from tests.transfer import projection

RESOURCE = "evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl"
PINS = {
    "tools/m01_resource_report.py": ("HEAD", "db89537b70db76b17cefd51e99f09a43fb2188b0"),
    RESOURCE: ("HEAD", "ce22ad50dd12de6dc63dbd58715d82857f94c5cd"),
    "jarvis/hermes_document.py": (
        "8480f771924b92b7b098ba5fe3086d753c7c2e64",
        "4857a3b005410efa0966114c4c3d4b968278a6fc",
    ),
    "tools/m06_l10_receipt_dev_test.py": ("HEAD", "f3546c85b30745335437e66680527a358c74a89d"),
    "tools/m02_pilot_reference.py": ("HEAD", "1b3de15cbc139af4231f41b84dd816100250bad7"),
    "tools/m01_context_fixture.py": ("HEAD", "37c146af8aa0d811e33010e9d373363abba3054b"),
}
F29 = "8cdef1e3fff8317077a5b617c76e78245e83dfc8:evidence/m06/relay-coverage-reuse-dev-20261213/"


def git(ref):
    return subprocess.check_output(["git", "--no-lazy-fetch", "show", ref], cwd=ROOT)


def overlay():
    """Only the four new shell files. Never apply the release patch to a checkout."""
    base = "fb89b5c9115cdb3f7eb2195554c4b9a6e6983d03:evidence/lot-09/m05-native-terminal-boundary-20261213/"
    fixture = "680394a40a6f242ab995309318b05d0f6aabb7cd:evidence/oracle/m04/relay-r3c-document-20261213/consultation-projection.json"
    combined = git(base + "m05-native-consultation-source-overlay.patch")
    original = git(base + "renderer_consultation.patch")
    require(blob(combined) == "ce7e09d3c34effc2911538413b8a71acb1799d30")
    require(blob(original) == "b3c9ac682a6379be56ad80c2e9916e29348710ad")
    path = Path("apps/desktop/src/app/shell")
    name = "m05-consultation-view.test.tsx"

    def apply(root, patch, *options):
        subprocess.run(
            ["git", "apply", "--no-index", *options, "-"], input=patch, cwd=root, check=True
        )

    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        for root, patch in ((a, original), (b, combined)):
            apply(root, patch, "--include=" + str(path) + "/*")
        old, new = Path(a) / path, Path(b) / path
        (old / name).write_bytes(git(base + name))
        (old / "m05-consultation-projection.fixture.json").write_bytes(git(fixture))

        def files(root):
            return {k.name: blob(k.read_bytes()) for k in sorted(root.iterdir())}

        pins = files(new)
        require(
            files(old) == pins
            and len(pins) == 4
            and pins[name] == "1c82e25de821b0bf2d18583c82b6eb4eaf84875a"
        )
        test_patch = (HERE / "patches/m05-dom.diff").read_bytes()
        apply(new, test_patch)
        changed = files(new)
        require(changed[name] != pins[name])
        apply(new, test_patch, "-R")
        require(files(new) == pins)
        return dict(
            overlay=blob(combined),
            shell_only=pins,
            with_tests=changed[name],
            reversed=True,
            build=False,
        )


def governance(root):
    """Use current M03 DEV comparison reports as evidence filters, never grants."""
    from astra2.strategy import impact, portfolio

    prefix = "d75c81f07c73e523e393a2287b7af0c10cdb23f1:"
    path = "evidence/oracle/reuse/m03-native-restore-20261213/"
    pins = {
        path + "native_excerpt.py": "bd2556cfa42ddfe6f66011438f5d6a49beb146ed",
        path + "test_restore_preflight.py": "6f36bd87e54e02aa687d60c33ab3e4b72cb5f704",
        path + "test_m02_m03_pilot.py": "7f8d831cea66508d9e362f68b2fd56a9392b53d1",
        path + "restore_preflight.py": "50af94689f5675b272ec9956b3685afa8dc482a2",
        "tools/m02_pilot_hermes_tool.py": "9915f0166dcf2ce071934efd09fc3cf40903a6bc",
    }
    for source, pin in pins.items():
        raw = git(prefix + source)
        require(blob(raw) == pin, source)
        (root / source).parent.mkdir(exist_ok=True, parents=True)
        (root / source).write_bytes(raw)
    sys.path[:0] = [str(root / path), str(root / "tools")]
    from test_m02_m03_pilot import report, rows
    from m02_pilot_hermes_tool import handle

    clean = report("clean")
    evidence = {}
    for case in ("clean", "tampered", "interrupted"):
        comparison = clean if case == "clean" else report(case)
        tasks = rows(clean, comparison)
        pilot = json.loads(handle({"tasks": tasks}))
        require(pilot["execution_authorized"] is False)
        # New synthetic dependency C magnifies the cost of a stale B.
        serial = {r["id"]: (1, r["priorite"], (), r["autorise"], r["preuve"], False) for r in tasks}
        serial["C"] = (1, 9, ("B",), True, True, False)
        advice = portfolio(serial, 2, "synthetic-only")
        require(advice["plan"] == (("B", "C") if case == "clean" else ("A",)))
        require(advice["plan"][0] == pilot["decision"])
        evidence[case] = dict(
            pilot=pilot["decision"],
            plan=advice["plan"],
            comparison=comparison["verdict"],
            resume=comparison["resume_authorized"],
            invalidation=impact(
                {k: v[2] for k, v in serial.items()}, () if case == "clean" else ("B",)
            ),
        )
    return evidence


def context():
    from tools.m01_context_fixture import compare_chat_preambles, make_fixture
    from astra2.resources import Block, pack

    tool_value = "independent-fixture-value"
    f = make_fixture("b" * 64, 2, "Use admitted tool only.", tool_value)
    body = dict(
        model="synthetic",
        max_tokens=80,
        stream=False,
        tools=[{"type": "function"}],
        messages=[
            dict(role="system", content="Keep NOT. Keep NOT."),
            dict(role="user", content=f.prompt),
        ],
    )

    # Non-token test double for the external counter. Never label bytes as tokens.
    def proxy(_, b):
        size = len(json.dumps(b, ensure_ascii=False).encode())
        return {"object": "response.input_tokens", "input_tokens": size}

    def count(blocks):
        candidate = dict(
            body,
            messages=[
                dict(role="system", content=" ".join(t for _, t in blocks)),
                body["messages"][1],
            ],
        )
        return compare_chat_preambles(
            proxy,
            body,
            candidate,
            prompt=f.prompt,
            expected_model="synthetic",
            output_budget=80,
            tool_value=tool_value,
        )["candidate_input_tokens"]

    result = pack(
        (Block("policy", "Keep NOT.", (), True, 0), Block("copy", "Keep NOT.", (), False, 0)),
        5000,
        80,
        count,
    )
    require(result["omitted"] == ["copy"])
    return dict(
        omitted=result["omitted"],
        byte_proxy_only=result["tokens"],
        exact_tokens=None,
        baseline_bytes=proxy(None, body)["input_tokens"],
    )


def exercise(root, views=None):
    verified_copy(ROOT, root)
    for path, (ref, pin) in PINS.items():
        raw = git(ref + ":" + path)
        require(blob(raw) == pin, path)
        (root / path).write_bytes(raw)
    sys.path[:0] = [str(root), str(root / SCRIPTS)]
    from jarvis.memory import document_page
    from jarvis.hermes_document import document_result, _checked_projection
    from tools.m06_l10_native_find_dev import verify_find_receipt
    from tools.m06_l10_receipt_dev_test import fixture, PATH, ENV
    from tools.m01_mission_timing import summarize
    from tools.m02_pilot_reference import reference, parse_pilot_json, pilot_task
    from examples import mission_fields

    raw = (root / LOG).read_bytes()
    report = summarize(raw, expected_blob=blob(raw))
    from tools.m01_resource_report import summarize as resources
    from astra2.resources import join_observation

    archive = resources((root / RESOURCE).read_bytes())
    telemetry = join_observation(report, archive)
    require(telemetry["observed_peak_bytes"] == 4671229952)
    require(join_observation(dict(report, unit="other"), archive) is None)
    fields = mission_fields(report)
    require(fields["tokens"] == (927, 871, 86) and fields["calls"] == 2)
    tasks = [pilot_task("A", True, True, 1), pilot_task("B", False, True, 3)]
    result = reference(parse_pilot_json(json.dumps(tasks)))
    require(result["decision"] == "A" and result["execution_authorized"] is False)
    skill = git(F29 + "receipt-skill-native-candidate/SKILL.md")
    h = hashlib.sha256(skill).hexdigest()
    require(
        blob(skill) == "486d74b7c5712d8c886bd9a8dfe87f3d5599a795"
        and ("RENDER_SHA256 " + h + " BYTES 2023").encode()
        in git(F29 + "F29_EXACT_CANDIDATE_RENDER_LOCAL.log")
    )
    trace = exposure(
        h, (("b", "fixed", (), ()), ("f", "fixed", (h,), (h,)), ("r", "fixed", (), ()))
    )
    require(trace == "EXPOSURE_ONLY")
    data = {}
    # Reproducible synthetic commit IDs in the isolated M06 fixture only.
    ENV.update(GIT_AUTHOR_DATE="2026-12-13T00:00:00Z", GIT_COMMITTER_DATE="2026-12-13T00:00:00Z")
    wires = {}
    for case in projection():
        i, doc = case["id"], case["document"]
        _, memory, grant = fixture(root, i.lower(), doc)
        pinned = memory.read_document(grant, PATH)
        require(pinned.blob == case["blob"])
        pages = [document_page(pinned, k) for k in range(len(pinned.segments))]
        quotes = doc.splitlines()
        queries = [case["literal"]]
        if i in ("D01", "D02"):
            quotes = quotes[:1]
        if i in ("D07", "D08"):
            queries.append("décision définitive")
            quotes = [doc[doc.index("décision définitive") :].strip()]
        for query in queries:
            args = dict(path=PATH, commit=grant.commit, find=query)
            result = document_result(grant, args, memory.read_document, lambda: True)
            hit = json.loads(_checked_projection(grant, args, result))
            check = visibility(hit["search"], tuple(quotes))
            require(check["visible"] == (query != "A-9"))
            if check["visible"]:
                for quote in quotes:
                    verified = verify_find_receipt(
                        grant,
                        PATH,
                        query,
                        quote,
                        pages,
                        hit,
                        lambda g, p: g == grant and p == PATH and memory.head() == g.commit,
                    )
                    require(
                        verified["claim_status"] == "UNKNOWN"
                        and verified["authority_granted"] is False
                    )
            if i in ("D05", "D06"):
                verdict = interpret(hit, contract="F-3:EUR:integer:unique:v1", current=True)
                require(verdict["status"] == "REPORTED_ONLY" and verdict["amount"][1] == 1)
                check["fee_eur"] = str(verdict["amount"][0])
                require(check["fee_eur"] + " EUR" == case["dev_oracle"])
            data[i + " " + query] = check
            # A *separate* M04 find_many request for M05. No conversion into
            # a single-query M06 receipt or hidden controller context.
            batch = dict(path=PATH, commit=grant.commit, find_many=[query])
            result = document_result(grant, batch, memory.read_document, lambda: True)
            wire = _checked_projection(grant, batch, result)
            require(result["searches"] == [hit["search"]] and result["source_blob"] == case["blob"])
            require(result["source_sha256"] == case["sha256"])
            for excerpt in result["searches"][0]["matches"]:
                require(
                    doc.encode()[excerpt["start_byte"] : excerpt["end_byte"]].decode()
                    == excerpt["excerpt"]
                )
            wires[i + " " + query] = hashlib.sha256(wire.encode()).hexdigest()
            if views is not None:
                views.append(dict(key=i + " " + query, wire=wire, sha256=wires[i + " " + query]))
    return dict(
        M01=fields,
        M01_partial=telemetry,
        M01_context=context(),
        M03=governance(root),
        M05=overlay(),
        M04_M05_wires=wires,
        M02="synthetic A",
        M04_M06=data,
        F29_archived_render=h,
        F29_synthetic_trace=trace,
        model=False,
        native_activation=False,
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        require(sys.argv[1:] in ([], ["--views"]))
        views = [] if sys.argv[1:] else None
        report = exercise(Path(tmp), views)
        print(json.dumps(report if views is None else views, indent=2, ensure_ascii=False))
