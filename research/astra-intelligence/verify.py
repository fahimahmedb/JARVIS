"""Verify the ASTRA handoff. No fetch. No writes in checkout. See README.md."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PY = [sys.executable, "-I", "-B"]
REGRESSION = "tools/test_m06_l10_receipt_lines_dev.py"
FEEDBACK = HERE/"fixtures/m02-feedback-7678932841.py.txt"
LEGACY = {
    "tools/m06_l10_receipt_dev_test.py": "f3546c85b30745335437e66680527a358c74a89d",
    "tools/test_m06_l10_transferred_receipt_dev.py": "8af2c72cf24d3d37422c58c5c367e77ba6dc851f",
}
M04 = "4857a3b005410efa0966114c4c3d4b968278a6fc"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest(name, mapped=None):
    seen = set()
    for line in (HERE/name).read_text().splitlines():
        digest, key = line.split("  ", 1)
        p = HERE/(mapped or {}).get(key, key)
        require(key not in seen and p.resolve().is_relative_to(HERE)
                and not p.is_symlink() and p.is_file() and sha(p.read_bytes()) == digest, key)
        seen.add(key)
    require(bool(seen), name)
    return len(seen)


def run(args, cwd=HERE, code=0):
    env = {"PATH":os.defpath, "LANG":"C.UTF-8", "GIT_CONFIG_NOSYSTEM":"1",
           "GIT_CONFIG_GLOBAL":os.devnull, "GIT_TERMINAL_PROMPT":"0",
           "GIT_NO_LAZY_FETCH":"1", "GIT_CEILING_DIRECTORIES":str(cwd.parent)}
    p = subprocess.run(args,cwd=cwd,env=env,capture_output=True,timeout=120)
    if p.returncode != code:
        raise RuntimeError(f"{args[0]} returned {p.returncode}\n" +
                           (p.stdout+p.stderr).decode(errors="replace")[-1600:])
    return p.stdout, p.stderr


def compare(script, archive, *args):
    raw, _ = run(PY+[str(HERE/script),*args])
    old = (HERE/"evidence"/archive).read_bytes()
    actual, expected = json.loads(raw), json.loads(old)
    if script == "measure.py":
        require(actual.pop("benchmark").keys() == expected.pop("benchmark").keys(),"benchmark fields")
        for key in ("python","system","machine"):
            del actual[key], expected[key]
    if script == "replay.py":
        del actual["python"], expected["python"]
    require(expected == actual, "mismatch "+archive)
    print(archive, "IDENTICAL_BYTES" if raw == old else "MATCH_STABLE_FIELDS")


def portable():
    n = manifest("evidence/study.sha256", {"README.md":"ETUDE.md"})
    require(n == 30, "study manifest")
    print("STUDY", n, "hashes OK")
    cmd = "import sys,unittest; sys.path.insert(0,'.'); unittest.main(module=None,argv=['u','discover','-s','tests','-p','test_dev.py','-v'])"
    _, err = run(PY+["-c",cmd])
    require(b"Ran 25 tests" in err and err.strip().endswith(b"OK"),"unittest count")
    print("ASTRA_DEV 25/25")
    compare("tests/transfer.py","transfer-dev.json")
    compare("sensitivity.py","sensitivity.json")
    compare("measure.py","dev.json")
    compare("examples.py","examples.json")
    sys.path.insert(0,str(HERE))
    from replay import FEEDBACK_SHA
    from tests.feedback import exercise
    raw = FEEDBACK.read_bytes()
    require(sha(raw) == FEEDBACK_SHA, "M02 feedback provenance")
    ns = {}
    exec(compile(raw,"<M02-7678932841>","exec"),ns)
    result = exercise(ns["project_feedback"])
    require(result == json.loads((HERE/"evidence/replay.json").read_bytes())["M02_diagnostics_only"],"feedback")
    print("M02 same_scope=32/32 stale_scope_unknown=32/32 wrong_same_scope_still_accepted=True")


def apply_temp(root, patch):
    # The only targets live in a new TemporaryDirectory without a Git checkout.
    line = ["git","-c","core.hooksPath=/dev/null","apply","--no-index","--whitespace=error-all"]
    path = HERE/"patches"/patch
    run(line+["--check",str(path)],root)
    run(line+[str(path)],root)


def suites(root, state, m04):
    legacy = "import sys,runpy; sys.path[:0]=['.','deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts']; runpy.run_module('tools.m06_l10_receipt_dev_test',run_name='__main__')"
    a,_ = run(PY+["-c",legacy],root)
    b,_ = run(PY+["tools/test_m06_l10_transferred_receipt_dev.py"],root)
    require(b"PASS_L10_RECEIPT_COMPOSITION_DEV=18/18" in a
            and b"PASS_SCOPE_M06_TRANSFERRED_RECEIPT_DEV=10/10" in b, "existing suites")
    print("M06",state,"existing_receipt=18/18 existing_transfer=10/10")
    red = state == "original"
    _,err = run(PY+[REGRESSION],root,int(red))
    require(b"Ran 5 tests" in err,"regression count")
    if red:
        require(re.findall(rb"^FAIL: (test_\w+)",err,re.M)==[b"test_negation",b"test_overlap"]
                and err.strip().endswith(b"FAILED (failures=2)"), "unexpected red baseline")
        print("M06 original expected_failures=test_negation,test_overlap other=3/3")
    else:
        require(err.strip().endswith(b"OK"),"regression green")
        print("M06 candidate regression=5/5")
    if m04:
        out,_ = run(PY+[str(HERE/"tests/compat_m04.py"),state],root)
        print(out.decode().strip())


def source_check(src, m04):
    from replay import verified_copy, blob, RECEIPT, NEED
    reference = json.loads((HERE/"evidence/replay.json").read_bytes())
    # Only the 13 named and pinned inputs plus two legacy tests are copied.
    with tempfile.TemporaryDirectory(prefix="astra-check-") as work:
        root = Path(work).resolve()
        require(not root.is_relative_to(src) and not root.is_relative_to(HERE),"use a separate TMPDIR")
        verified_copy(src,root)
        for path, digest in LEGACY.items():
            raw = (src/path).read_bytes()
            require(blob(raw)==digest,"source drift "+path)
            (root/path).write_bytes(raw)
        if m04:
            raw = m04.read_bytes()
            require(blob(raw)==M04 and sha(raw)=="5a163efb45b43911d3fb7642addad0d6f181ca75b4c5689f04a4121c7937a8da","M04 pin")
            (root/"jarvis/hermes_document.py").write_bytes(raw)
        print("SOURCE pinned_replay=13 pinned_existing_tests=2 m04="+str(bool(m04)))
        compare("replay.py","replay.json","--source",str(root),"--feedback",str(FEEDBACK))
        diff,_ = run(PY+["replay.py","--source",str(root),"--show-diff"])
        require(diff == (HERE/"patches/receipt.diff").read_bytes(),"diff drift")
        target = root/RECEIPT
        before = target.read_bytes()
        apply_temp(root,"receipt-tests.diff")
        suites(root,"original",m04)
        apply_temp(root,"receipt.diff")
        require(blob(target.read_bytes())==reference["variant_blob"] and
                sha(target.read_bytes())==reference["candidate_sha256"],"unexpected variant")
        suites(root,"candidate",m04)
        for p in ("receipt.diff","receipt-tests.diff"):
            run(["git","apply","--no-index","--reverse",str(HERE/"patches"/p)],root)
        require(not (root/REGRESSION).exists() and target.read_bytes()==before, "patch reversal")
        require(all((src/p).read_bytes()==(root/p).read_bytes() for p in [*NEED,*LEGACY]),"source mismatch")
        print("PATCH exact_diff=True checked=2 reversed=2 original_inputs_unchanged=15")
    require(not root.exists(),"temporary copy not removed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,help="read-only JARVIS checkout (Linux, Git)")
    parser.add_argument("--m04",type=Path,help="optional exact hermes_document.py blob from PR 24")
    args = parser.parse_args()
    require(sys.flags.isolated and sys.dont_write_bytecode and __debug__,"run python3 -I -B verify.py")
    require(not args.m04 or args.source,"--m04 requires --source")
    n = manifest("SHA256SUMS")
    portable()
    if args.source:
        source_check(args.source.resolve(),args.m04)
    else:
        print("SOURCE SKIP (supply --source for the DEV modules and patch checks)")
    if not args.m04:
        print("M04 PR24 SKIP (optional --m04)")
    require(n == manifest("SHA256SUMS"),"manifest changed")
    print("PASS_LOCAL_DEV_ONLY model=False activation=False")


if __name__ == "__main__":
    main()
