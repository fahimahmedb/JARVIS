"""Latency of the local end-to-end read-only recommendation and each dependency."""

from pathlib import Path
import sys
import platform
import json
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import board_trial as b  # noqa: E402
from experiment import bench  # noqa: E402
from astra2.strategy import impact  # noqa: E402


def fixture(n):
    f = b.case()
    if n > 3:
        f = replace(
            f,
            cards=tuple(
                b.Card(
                    f"demo-{k}",
                    (),
                    "ready",
                    1,
                    k + 1,
                    None,
                    True,
                    True,
                    False,
                    "estimate-" + str(k),
                )
                for k in range(n)
            ),
            spent=0,
            now=0,
            budget=n + 1,
        )
    return f


def measure(n, project, ddl):
    f = fixture(n)
    pin = b.fingerprint(f)
    with b.board(f, ddl) as (conn, _):

        def read():
            conn.execute("BEGIN")
            try:
                return project(
                    conn,
                    project_id=f.project,
                    tenant=f.tenant,
                    scope_attested=True,
                    snapshot_current=True,
                    changed=(),
                    impact_fn=impact,
                )
            finally:
                conn.execute("ROLLBACK")

        def total():
            return b.review(conn, project, f, expected=pin, attest=lambda p: p, evidence={})

        r = total()
        b.require(
            r["status"] == "DEV_ADVICE" and r["value"] == (12 if n == 3 else n * (n + 1) // 2)
        )
        return dict(n=n, graph_only=bench(read), advice=bench(total), value=r["value"])


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                arch=platform.machine(),
                python=platform.python_version(),
                model=False,
                scope="isolated fixture; verification callback is a double",
                rows=[measure(n, *b.load()) for n in (3, 10, 14)],
            ),
            indent=2,
        )
    )
