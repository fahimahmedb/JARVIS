"""M05 sparse exact-preimage overlay witness; no product import or execution."""
import hashlib, os, pathlib, subprocess, sys
ROOT = pathlib.Path(__file__).parent
TREE = ROOT / "overlay-tree"
PATCH = ROOT / "candidate.patch"
BEFORE = {
 "apps/desktop/src/app/chat/index.tsx": "fe0b30ebf55962c05ca29f1a8b80f9725fde60cc",
 "apps/desktop/src/app/chat/runtime-backfill.test.tsx": "1a04b502c9270ecaaeb9c5c569fe60ac0796ec49",
 "apps/desktop/src/entry.ts": "dbd20e5109416b7618fe1f064aa792c3a24d2481",
 "hermes_cli/web_server_dashboard.py": "d7f276a6d8c14988562025a7b43cce511faeead1",
}
AFTER = {
 "apps/desktop/src/app/chat/index.tsx": "4a0f70ceabe693a3181643c594d12cc9d3ff994d",
 "apps/desktop/src/app/chat/runtime-backfill.test.tsx": "214b2525012be5547284536d551f05f3594c5280",
 "apps/desktop/src/entry.ts": "d0f0a4cffdccb901c4428f04d27945bd99b64cf7",
 "hermes_cli/web_server_dashboard.py": "a1ff84bd5dac4cdd3a1c7de9178140fd52d757b3",
 "apps/desktop/src/app/shell/m05-consultation-core.ts": "b98e569f635597d8f5cf5a63660de4f85ee58592",
 "apps/desktop/src/app/shell/m05-consultation-summary.ts": "3731b4306767f8c4592f65c8c0a6f54d77aedb56",
 "apps/desktop/src/app/shell/m05-consultation-view.tsx": "17f0ba74e647e8b2afe6842d79a1cf873f842272",
 "apps/desktop/src/app/shell/m05-consultation-view.test.tsx": "ba42e9ff78b43a5c8866006ee41455c157b3e5db",
 "apps/desktop/src/app/shell/m05-consultation-projection.fixture.json": "979100eaf07db4b9183ea510e83e01c0e26cbf1e",
}
def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
def check_files(label, pins):
    observed = {p.relative_to(TREE).as_posix() for p in TREE.rglob("*") if p.is_file()}
    assert observed == set(pins), (label, observed ^ set(pins))
    total = 0
    for name, expected in pins.items():
        p = TREE / name
        assert p.is_file() and not p.is_symlink()
        data = p.read_bytes()
        assert blob(data) == expected, (label, name, blob(data), expected)
        total += len(data)
        print(label, name, expected, len(data), flush=True)
    return total
ENV = {"PATH": "/usr/bin:/bin", "HOME": str(ROOT), "LANG": "C",
       "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
       "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": ""}
def apply(label, args, expected=0):
    cmd = ["/usr/bin/git", "--no-optional-locks", "apply", "--whitespace=nowarn", *args, str(PATCH)]
    proc = subprocess.run(cmd, cwd=TREE, env=ENV, capture_output=True, text=True, timeout=15)
    print(label, "EXIT", proc.returncode, flush=True)
    if proc.stdout: print(proc.stdout, end="")
    if proc.stderr: print(proc.stderr, end="")
    if expected == 0: assert proc.returncode == 0
    else: assert proc.returncode != 0
print("PYTHON", sys.version.split()[0], "EUID", os.geteuid(), flush=True)
assert not (TREE / ".git").exists()
assert blob(PATCH.read_bytes()) == "0ec595fab46f95e6205326d84627664e40d3f987"
print("PATCH_PIN", blob(PATCH.read_bytes()), flush=True)
before = check_files("PREIMAGE", BEFORE)
apply("FORWARD_CHECK", ["--check"])
assert check_files("AFTER_CHECK_UNCHANGED", BEFORE) == before
apply("FORWARD_APPLY", [])
after = check_files("POSTIMAGE", AFTER)
apply("DUPLICATE_CHECK_NEGATIVE", ["--check"], expected=1)
assert check_files("AFTER_NEGATIVE_UNCHANGED", AFTER) == after
apply("REVERSE_CHECK", ["--reverse", "--check"])
apply("REVERSE_APPLY", ["--reverse"])
assert check_files("RESTORED", BEFORE) == before
print("RESULT 4/4 preimages, 9/9 postimages, 4/4 restored; 4 git successes + 1 negative")
print("SPARSE_BYTES", before, after, "delta", after-before)
print("NO_FULL_STOCK_NO_PRODUCT_EXECUTION")
