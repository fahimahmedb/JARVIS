"""Local two-process regression with an isolated home, no pairing codes printed."""

import contextlib, io, json, os, secrets, subprocess, sys, tempfile
from pathlib import Path
import chat


def child(path, phase):
    chat.HOME = Path(path)
    chat.admin("init")
    chat.recover()

    def no_model(*a, **kw):
        raise AssertionError("Unexpected model request")

    chat.generate = no_model
    with chat.open_persistence(
        chat.profile_scope(home=chat.HOME), eager=True
    ) as chat.STORE:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            chat.admin("pair")
        with chat.tx() as db:
            client = chat.login(db, buf.getvalue().strip())

        def ask(q):
            data = dict(
                cid=secrets.token_hex(16), tid=secrets.token_hex(16), question=q
            )
            for _ in range(2):
                with chat.tx() as db:
                    chat.submit(db, chat.authorize(db, client), data)
            assert chat.process(check_model=True)
            assert not chat.process()
            with chat.tx() as db:
                (t,) = chat.display(db, chat.authorize(db, client), data["cid"])[
                    "turns"
                ]
                assert (
                    t["receipt"]["attempts"] == 1 and t["receipt"]["model_calls"] == 0
                )
                return t

        if phase == "train":
            q = "/apprendre charge 0,0,2 1,0,4 0,1,1 1,1,6 | 3,2,24 4,1,21"
            assert "Aucun changement" in ask(q[:-2] + "22")["answer"]
            t = ask(q)
            print(t["receipt"]["program"])
        else:
            t = ask("/calcul charge 5 7")
            assert "= 110" in t["answer"]
            print(t["receipt"]["program"])
            assert "retirée" in ask("/retirer charge")["answer"]
            assert "absente" in ask("/calcul charge 5 7")["answer"]
            chat.admin("revoke")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if os.environ.get("REHEARSE_HOME") != sys.argv[1]:
            raise ValueError
        child(*sys.argv[1:])
    else:
        with tempfile.TemporaryDirectory() as d:
            results = [
                subprocess.check_output(
                    [sys.executable, "-BS", __file__, d, p],
                    env=dict(os.environ, REHEARSE_HOME=d),
                )
                for p in ("train", "use")
            ]
            assert results[0] == results[1]
            print("PASS 2 processes", results[0].decode().strip())
