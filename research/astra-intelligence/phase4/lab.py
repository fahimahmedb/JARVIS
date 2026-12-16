"""Private, isolated DEV imports. No downloads or shared runtime."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
III = ROOT.parent / "phase3"
II = ROOT.parent / "phase2"
if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode):
    raise SystemExit("use python3 -I -B")
sys.path[:0] = list(map(str, (ROOT, III, II, ROOT.parent)))
from pins import module, source, verify

R08 = "ae7f6f682a3c08af9636b26266428cfab6051b6f"
STRESS = "8c10e1f9348a2ebf6af0665c25c78d075faaccb6"


def bound_team():
    return module("r08_bound_team", source(
        R08, "evidence/r08/team-policy-7732717775/bound_team.py",
        "7718ee70f5dc7d906aebcd8dce533060f5136dac"))


def r08_stress():
    return module("r08_stress", source(
        STRESS, "evidence/r08/g01-witness-preservation-stress-20261216/witness.py",
        "8ee359e216fbddbac01e5861c23badcf6f3a1a87"))


def assignment_copy(patched):
    verify((III/"astra3/team.py").read_bytes(), "e473156d8d909c3ccc307eb9da928b2ab7ab143e")
    return package_copy(("assignment",) if patched else ())


@contextmanager
def package_copy(changes):
    """Call once per process before loading the real Astra and R08 modules."""
    if any(n.split('.')[0] in ('astra2', 'astra3') for n in sys.modules):
        raise RuntimeError("fresh interpreter required")
    target = Path("research/astra-intelligence/phase2/astra2")
    pins = {"assignment": ("resources.py", "f73922d7ad2033780583259e5c3887067f3775cd"),
            "portfolio": ("strategy.py", "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e")}
    original = {file:verify((II/"astra2"/file).read_bytes(),pin)
                for file,pin in pins.values()}
    if not changes:
        yield
        return
    with tempfile.TemporaryDirectory(prefix="astra-stage-") as work:
        source_dir = Path(work) / target
        shutil.copytree(II/"astra2", source_dir)
        args = ["git", "apply", "--no-index", "--whitespace=error"]
        patches = [str(ROOT/"patches"/(change+".patch")) for change in changes]
        subprocess.run([*args, "--check", *patches], check=True, cwd=work)
        subprocess.run([*args, *patches], check=True, cwd=work)
        sys.path.insert(0, str(source_dir.parent))
        try:
            from astra2 import resources
            assert Path(resources.__file__).resolve() == (source_dir/"resources.py").resolve()
            for change in changes:
                file=pins[change][0]
                assert (source_dir/file).read_bytes() != original[file]
            yield
        finally:
            sys.path.pop(0)
            subprocess.run([*args, "-R", *patches], check=True, cwd=work)
            for file,raw in original.items():
                assert (source_dir/file).read_bytes() == raw


CANON = "c40178fcf47db9aa1344ee78046975927d12654a"
M03_DIR = "evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/"


def keyed_recourse():
    return module("m03_keyed_recourse", source(
        CANON,M03_DIR+"s08-keyed-recourse-dev/m03_keyed_recourse.py",
        "5df7a56c295822879563129b1e7dee3b43048c2c")).compare_recourse
