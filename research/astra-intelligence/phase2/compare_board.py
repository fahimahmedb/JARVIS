"""Interleave old/new advisers on the SAME connection, pinned inputs and grants."""

import json
from pathlib import Path
from statistics import median
import tempfile
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import board_trial as b  # noqa: E402
from measure_board import fixture  # noqa: E402

BEFORE = "df47642eb15753c2d20b91e743ab0a96358a246f"


def profile(old, n, k):
    project, ddl = b.load()
    frame = fixture(n)
    previous = old.Frame(**dict(vars(frame), cards=tuple(old.Card(**vars(c)) for c in frame.cards)))
    pin = b.fingerprint(frame)
    b.require(old.fingerprint(previous) == pin)
    args = dict(expected=pin, attest=lambda p: p, evidence={})
    with b.board(frame, ddl) as (conn, _):

        def run(fn, subject):
            return fn(conn, project, subject, **args)

        expected = run(old.review, previous)
        b.require(expected["status"] == "DEV_ADVICE" and run(b.review, frame) == expected)
        versions = [("old", old.review, previous), ("new", b.review, frame)]
        times = []
        for i in range(12):
            row = {}
            for name, fn, subject in versions[:: (-1 if i % 2 else 1)]:
                t, c = time.perf_counter_ns(), time.process_time_ns()
                for _ in range(k):
                    result = run(fn, subject)
                wall, cpu = time.perf_counter_ns() - t, time.process_time_ns() - c
                b.require(result == expected)
                row[name] = [round(wall / k / 1000, 3), round(cpu / k / 1000, 3)]
            times.append(row)
        return dict(
            n=n,
            per_pass=k,
            identical=True,
            median_us={v: [median(t[v][i] for t in times) for i in (0, 1)] for v in ("old", "new")},
            faster=sum(t["new"][0] < t["old"][0] for t in times),
            wall_cpu_us=times,
        )


def run():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "prior"
        base.mkdir()
        (base / "__init__.py").touch()
        for name, pin in [
            ("strategy", "74f89836e1ae7a64a8b50e722e24bc2d01d40cb3"),
            ("board", "3c9322617e47238e223766400d7143f2fbaaacf8"),
        ]:
            raw = b.git(BEFORE + ":research/astra-intelligence/phase2/astra2/" + name + ".py")
            b.require(b.blob(raw) == pin)
            (base / (name + ".py")).write_bytes(raw)
        sys.path.insert(0, tmp)
        from prior import board as old

        return dict(
            before=BEFORE,
            model=False,
            synthetic=True,
            order="AB/BA",
            rows=[profile(old, n, k) for n, k in [(3, 24), (10, 4), (14, 1)]],
        )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
