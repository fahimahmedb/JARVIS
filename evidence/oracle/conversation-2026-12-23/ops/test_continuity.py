import unittest
from datetime import datetime, timezone
from continuity import measure


def group(t, ver="a", boot="b", offset=0):
    unit = dict(
        ActiveState="active",
        MainPID="1",
        InvocationID="abc",
        NRestarts="0",
        MemoryMax="100",
    )
    a = dict(
        boot=boot,
        version=ver,
        enabled=True,
        mono=t + offset,
        utc=datetime.fromtimestamp(t, timezone.utc).isoformat(),
    )
    a["jarvis-chat"] = a["jarvis-qwen"] = unit
    return dict(
        mono=a,
        model=dict(model=True, chat=True),
        integrity=dict(versions={}, build=ver, enabled=True, integrity=True),
    )


class Monitor(unittest.TestCase):
    def test_windows(self):
        for d in (1, 7, 30):
            r = measure((group(t) for t in range(0, d * 86400 + 1, 900)), d * 86400)
            self.assertEqual(r["elapsed_days"][-1], d)
            self.assertEqual(r["production"], "unqualified")

    def test_breaks(self):
        for g in (
            group(900, ver="b"),
            group(900, boot="c"),
            group(900, offset=8),
            {},
            group(1200),
        ):
            self.assertEqual(measure([group(0), g], 1200)["continuous_seconds"], 0)
        self.assertEqual(
            measure([group(0), group(900)], 2200)["observation"], "unknown"
        )
