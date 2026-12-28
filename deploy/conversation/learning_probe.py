"""Periodic synthetic rehearsal. No live chat writes, no external or model requests."""

import contextlib, datetime, fcntl, hashlib, io, json, os, secrets, shutil, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
import chat
import skills_runtime

CASES = {
    "surface": lambda a, b: a * b,
    "stock": lambda a, b: 80 + a - b,
    "charge": lambda a, b: 2 + a * (2 + 3 * b) - b,
}


def require(ok):
    if not ok:
        raise ValueError("probe failed")


def step(path, phase):
    chat.HOME = path
    chat.admin("init")
    chat.recover()

    def refuse(*a, **kw):
        raise RuntimeError("model disabled")

    chat.generate = chat.ready = refuse
    with chat.open_persistence(
        chat.profile_scope(home=path / "hermes"), eager=True
    ) as chat.STORE:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            chat.admin("pair")
        with chat.tx() as db:
            token = chat.login(db, buf.getvalue().strip())

        def ask(q):
            data = dict(
                cid=secrets.token_hex(16), tid=secrets.token_hex(16), question=q
            )
            for _ in range(2):
                with chat.tx() as db:
                    chat.submit(db, chat.authorize(db, token), data)
            require(chat.process(True) and not chat.process())
            with chat.tx() as db:
                (t,) = chat.display(db, chat.authorize(db, token), data["cid"])["turns"]
                require(
                    t["receipt"]["attempts"] == 1 and t["receipt"]["model_calls"] == 0
                )
                return t

        results = {}
        for name, f in CASES.items():
            if phase == "train":

                def pair(x, y):
                    return f"{x},{y},{f(x,y)}"

                q = (
                    f"/apprendre {name} "
                    + " ".join(pair(*p) for p in [(0, 0), (0, 1), (1, 0), (1, 1)])
                    + " | "
                    + pair(2, 3)
                    + " "
                )
                require("Aucun changement" in ask(q + f"3,4,{f(3,4)+1}")["answer"])
                t = ask(q + pair(3, 4))
                results[name] = [t["tid"], t["receipt"]["program"]]
            else:
                for x, y in [(5, 7), (-8, 9), (11, -3)]:
                    t = ask(f"/calcul {name} {x},{y}")
                    require(
                        t["answer"].splitlines()[0] == f"{name}({x}, {y}) = {f(x,y)}"
                    )
                    require(
                        t["receipt"]["program"] == expected[name][1]
                        and t["receipt"]["lesson"] == expected[name][0]
                    )
                require("retirée" in ask("/retirer " + name)["answer"])
                require("absente" in ask("/calcul " + name + " 1 2")["answer"])
        if phase == "use":
            chat.admin("revoke")
        print(json.dumps(results))


def admitted(home):
    with contextlib.closing(
        sqlite3.connect(
            (home / "control.db").as_uri() + "?mode=ro", uri=True, timeout=2
        )
    ) as db:
        db.row_factory = sqlite3.Row
        if (home / "STOP").exists():
            return None
        p = db.execute("SELECT * FROM policy WHERE id=1").fetchone()
        if not p["enabled"] or p["until"] <= time.time():
            return None
        if db.execute(
            "SELECT 1 FROM turns WHERE status IN ('queued','running')"
        ).fetchone():
            return None
        if db.execute(
            "SELECT 1 FROM trials WHERE status IN ('building','testing','staging','queued')"
        ).fetchone():
            return None
        return p["epoch"]


def periodic(home):
    now = int(time.time())
    slot = now // 21600
    version = skills_runtime.release_id()
    if not admitted(home) or shutil.disk_usage(home).free < 2**30:
        return
    cache = home.parent / "probe-runs"
    cache.mkdir(mode=0o700, exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        done = cache / f"{slot}.json"
        if done.exists():
            return
        epoch = admitted(home)
        if not epoch:
            return
        report = dict(
            slot=slot,
            utc=now,
            build=version,
            probe=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            result="interrupted",
        )
        with done.open("x") as f:
            json.dump(report, f)
        start = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(dir=cache) as d:
                values = {}
                for phase in ["train", "use"]:
                    require(
                        admitted(home) == epoch
                        and skills_runtime.release_id() == version
                    )
                    cmd = [sys.executable, "-BS", __file__, phase, d]
                    proc = subprocess.run(
                        cmd,
                        input=json.dumps(values),
                        text=True,
                        capture_output=True,
                        timeout=30,
                        check=True,
                        env=dict(
                            PATH="/usr/bin:/bin",
                            # Direct deterministic runs need no shell-specific
                            # PYTHONPATH; the child script's own directory is
                            # already importable by Python.
                            PYTHONPATH=os.environ.get("PYTHONPATH", ""),
                            JARVIS_HOME=d,
                        ),
                    )
                    values = json.loads(proc.stdout)
                require(
                    admitted(home) == epoch and skills_runtime.release_id() == version
                )
                report.update(result="pass", families=list(CASES), unseen=9, negative=6)
        except Exception as exc:
            report.update(result="incomplete", error=type(exc).__name__)
            raise
        finally:
            report.update(seconds=round(time.monotonic() - start, 3))
            tmp = done.with_suffix(".tmp")
            tmp.write_text(json.dumps(report))
            tmp.replace(done)
            print(json.dumps(report))


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) == 1:
        periodic(chat.HOME)
    else:
        folder = Path(sys.argv[2])
        require(
            folder == chat.HOME
            and folder.parent.name == "probe-runs"
            and sys.argv[1] in ("train", "use")
        )
        expected = json.load(sys.stdin)
        step(folder, sys.argv[1])
