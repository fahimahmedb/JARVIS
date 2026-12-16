"""Materialize only the exact pinned sources in a new disposable scratch.
Receive one JSON object with {path: UTF-8 text} on stdin. No network or real
project access. Fail before any source execution if a Git blob differs.
"""
import hashlib, json, os, pathlib, platform, runpy, sqlite3, subprocess, sys, tempfile
PINS = {"jarvis/core.py":"8d94f837c7c40f39e9478fda6715012883c5c6fe","jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51","jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56","jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4","jarvis/supervisor.py":"1abc6f00e0433c47b7ce999c20a2a374989b14cb","tests/test_core.py":"fccd5edd90bbccb9e13f99ae159a18be4faf4953","tests/test_supervisor.py":"5ee95fe0075f900a2ac626f638e7cb4040e69608","jarvis/m04_controller.py":"066ddd668232ce908fad63fd4a716c544bed9034","jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a","jarvis/github_document.py":"13b895e77c469aac565068a063cf4ee0d8c9cd27","p1.patch":"f84936e590f625d967c75014aff4b6e45da11db9","p2.patch":"caf72944477b2bc88bdc1479f363effdc19011de","p3.patch":"f62bcbd7a21a8be9183f8d1cb02586f0baa77017","p4.patch":"a389aeecdaad23733a5ddaa9943ddff1d6a85b2b","tests/test_consumer.py":"ddbf40d93cfe56c9cc89a59a81b10682e4604e7c","tests/m06_witness.py":"3a5219ff14b834ed6d57bb854abf62562ea31c5b","tools/recovered_skill_guards.py":"33bf7ffaeac5e7147f5584022d64919c3bed4c21","tools/m06_l10_receipt_dev.py":"c6dad37397d7aa2853b3b05822baff6bb5d619f8","tools/m06_l10_transferred_receipt_dev.py":"e494599e204e6dbd5f1a30ae8210a467f2412a6a","tools/m06_l10_native_find_dev.py":"b378c99e4814f1982f9f681756fd27730f98653a","deploy/hermes/upstream-reference/MANIFEST.json":"f74b68036915ae1d359068860e4eebada03d9fe6","deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py":"e824ef56bb7b4092e82c80af9cac0c957abd2caf","deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py":"072f4680c4fdf8059ca68c7930f303023ee92411"}
def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

def main():
    print("M06_INPUT_READY", flush=True)
    inputs = {}
    while set(inputs) != set(PINS):
        line = sys.stdin.readline()
        assert line, "INPUT_EOF"
        if not line.strip():
            continue
        group = json.loads(line)
        assert type(group) is dict and group and set(group) <= set(PINS) and not (set(group) & set(inputs)), "PIN_BATCH"
        inputs.update(group)
        print("M06_INPUT_BATCH", len(inputs), len(PINS), flush=True)
    assert set(inputs) == set(PINS), "PIN_SET"
    raw = {}
    for name, oid in PINS.items():
        data = inputs[name].encode("utf-8")
        assert blob(data) == oid, (name, oid, blob(data))
        raw[name] = data
        print("PIN", name, oid, len(data), flush=True)
    code = 99
    with tempfile.TemporaryDirectory(prefix="m06-lease-citation-relay1424-") as directory:
        root = pathlib.Path(directory)
        work = root / "work"
        work.mkdir()
        (root / "home").mkdir()
        (root / "tmp").mkdir()
        os.environ.clear()
        os.environ.update(PATH="/usr/local/bin:/usr/bin:/bin", HOME=str(root/"home"),
                          TMPDIR=str(root/"tmp"), LANG="C", LC_ALL="C",
                          GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
                          GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file")
        tempfile.tempdir = str(root/"tmp")
        print("RUNTIME", platform.python_version(), sqlite3.sqlite_version,
              sqlite3.threadsafety, platform.platform(), flush=True)
        for name, data in raw.items():
            dest = work / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        for name in ("p1.patch","p2.patch","p3.patch","p4.patch"):
            subprocess.run(["/usr/bin/patch","-p1","-f","-F","0"],
                           cwd=work,input=raw[name],check=True,timeout=10)
        for name, expected in {
            "jarvis/core.py":"d15f2904097cacf778d1f7acc77739e145cb089e",
            "jarvis/supervisor.py":"463a3c73d102f26c35d958deac1e64f4b396d72e",
        }.items():
            actual=blob((work/name).read_bytes())
            assert actual == expected, (name, expected, actual)
            print("RECONSTRUCTED",name,actual,flush=True)
        sys.path[:0] = [str(work),str(work/"tests")]
        try:
            runpy.run_path(str(work/"tests/m06_witness.py"),run_name="__main__")
        except SystemExit as exc:
            code = exc.code
        print("TEST_EXIT", code, "TEMP_REMAINDERS", list((root/"tmp").iterdir()),flush=True)
        assert not list((root/"tmp").iterdir()), "FIXTURE_CLEANUP"
    print("SCRATCH_REMOVED", not root.exists(), flush=True)
    return code

if __name__ == "__main__":
    raise SystemExit(main())
