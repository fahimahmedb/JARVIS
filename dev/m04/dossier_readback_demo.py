"""Print a fixture of the two historical projection outcomes. Local DEV only."""
import tempfile
from pathlib import Path

from dev.m04.dossier_readback_bridge import HistoricalReadback, historical_readback_brief
from jarvis.core import Refusal, canonical, digest
from jarvis.m03_dossier_delivery import Delivery
from tests.test_m06_literal_archive import archived_fixture


def demo():
    questions = ("documents", "perimetre", "tests", "activation", "actuel")
    with tempfile.TemporaryDirectory(prefix="m04-readback-state-") as state:
        owner = Delivery(Path(state) / "offline")
        with tempfile.TemporaryDirectory(prefix="m04-readback-source-") as source:
            root, _, _, raw = archived_fixture(Path(source))
            report = owner.run("fixture-only",raw,digest(raw),root=root,mode="HISTORICAL_CAPTURE_ONLY")
        identity = HistoricalReadback("fixture-only",1,digest(raw),report["delivery_sha256"],
                                      report["report"]["report_sha256"])
        nominal = historical_readback_brief(owner,identity,questions)
        before = owner.status(identity.request_id)
        crossed_readback = []

        class GateTransitions:
            status = staticmethod(owner.status)

            def readback(self, *args, **kwargs):
                data = owner.readback(*args, **kwargs)
                owner.set_stop(True)
                owner.set_stop(False)
                crossed_readback.append(True)
                return data

        try:
            paused = historical_readback_brief(GateTransitions(),identity,questions)
        except Refusal:
            paused = None
        after = owner.status(identity.request_id)
        assert before["attempts"] == after["attempts"] == 1
        assert after["stop_epoch"] == before["stop_epoch"] + 2 and crossed_readback == [True]
        assert paused is None and not Path(source).exists()
        return dict(nominal={"publication": nominal},
                    interrupted={"publication": paused},
                    source_archive_absent_at_readback=True, performed_attempts=1,
                    scope="LOCAL_HISTORICAL_SYNTHETIC_PROJECTION", new_model_calls=0, network_deliveries=0)


if __name__ == "__main__":
    print(canonical(demo()))
