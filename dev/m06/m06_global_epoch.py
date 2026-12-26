"""M06 independent GLOBAL fence check for M03's fresh epoch restriction."""
import json
from pathlib import Path
import tempfile

from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
from jarvis.core import Store, Refusal
from tests.test_m03_authorized_advice_readback import setup, context


def result(ctl, wire, root, db, cache):
    with Store(db,cache) as read, Store(db,cache) as fence, fence.tx():
        current=ctl.read_result(read,wire)
        return advice_for_current(ctl,read,fence,signed_read=wire,current_readback=current,
                                  checkpoint_dir=root,may_release=lambda:True)


def stats(db, cache):
    with Store(db,cache) as s:
        leases=s.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        return leases, s.status()["receipts"]


def main():
    with tempfile.TemporaryDirectory(prefix="m06-global-advice-epoch-") as p:
        root=Path(p).resolve()
        setup(root,"contradiction")
        ctl,db,cache,wire=context(root)
        before=stats(db,cache)
        view=result(ctl,wire,root,db,cache)
        assert before[0]==1 and len(before[1])==1
        assert view.status==BOUND and view.advice and view.version
        with Store(db,cache) as stop:
            stop.stop()
        try:
            result(ctl,wire,root,db,cache)
        except Refusal:
            pass
        else:
            raise AssertionError("an active global STOP displayed facts")
        with Store(db,cache) as resume:
            resume.stop(value=False)
        permitted=result(ctl,wire,root,db,cache)
        assert permitted.status==COUNT_ONLY and permitted.readback==view.readback
        assert permitted.advice is permitted.resolve is permitted.version is None
        assert stats(db,cache)==before
        print(json.dumps({"scope":"DEV_GLOBAL_EPOCH_NATIVE_SIGNED_READBACK","before":view.status,
                          "during":"REFUSED","after":permitted.status,"same_receipts":True,
                          "attempt_count":1,"second_effect":False,"real_restore_or_gateway":False},sort_keys=True))


if __name__=="__main__":
    main()
