"""Generate one reversible additive DEV diff on stdout or exercise it in scratch.
No changes to the caller's checkout. Importing the package has no side effects."""

import argparse
import difflib
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DEST = Path("tools/astra_dev")
MODULES = {
    "strategy": ("feedback", "information"),
    "board": ("strategy",),
    "reasoning": ("strategy",),
    "domain": ("reasoning",),
    "resources": ("reasoning",),
    "evidence": ("strategy",),
    "science": ("strategy",),
    "evaluation": ("paired", "reasoning"),
    "protocol": ("evaluation", "evidence"),
    "feedback": (),
    "information": (),
    "paired": (),
    "m02_feedback": (),
}
OWNERS = {
    "M01": ("resources", "evaluation"),
    "M02": ("domain", "m02_feedback", "protocol"),
    "M03": ("board", "resources", "science"),
    "M04": ("evidence", "domain"),
    "M06": ("science", "evidence", "protocol"),
}


def contents(owner):
    names = set()

    def include(name):
        if name in names:
            return
        names.add(name)
        for dep in MODULES[name]:
            include(dep)

    for name in MODULES if owner == "all" else OWNERS[owner]:
        include(name)
    result = {"__init__.py": '"""Offline DEV advisers. No registration or activation."""\n'}
    for name in sorted(names):
        if name == "m02_feedback":
            src = HERE.parent / "fixtures/m02-feedback-7678932841.py.txt"
            if (
                hashlib.sha256(src.read_bytes()).hexdigest()
                != "08a5bfe48fc0b06d0ec77b83a9a12debbe299c3a9245df3f8f90edf46366c77d"
            ):
                raise ValueError("M02 pin")
        elif name in ("paired", "information", "feedback"):
            src = HERE.parent / "prototypes" / (name + ".py")
        else:
            src = HERE / "astra2" / (name + ".py")
        result[name + ".py"] = src.read_text().replace("from prototypes.", "from .")
    return result


def make(owner):
    diff = []
    for name, source in contents(owner).items():
        path = (DEST / name).as_posix()
        diff.extend([f"diff --git a/{path} b/{path}\n", "new file mode 100644\n"])
        diff.extend(
            difflib.unified_diff([], source.splitlines(keepends=True), "/dev/null", "b/" + path)
        )
    return "".join(diff).encode()


def exercise(owner):
    patch = make(owner)
    with tempfile.TemporaryDirectory() as tmp:

        def apply(*opts):
            subprocess.run(
                ["git", "apply", "--no-index", "--whitespace=error-all", *opts, "-"],
                cwd=tmp,
                input=patch,
                check=True,
            )

        apply("--check")
        apply()
        modules = contents(owner)
        for name, source in modules.items():
            if (Path(tmp) / DEST / name).read_bytes() != source.encode():
                raise ValueError(name)
        smoke = """import sys,importlib
sys.path.insert(0,'tools')
for name in sys.argv[1:]:
    importlib.import_module('astra_dev.'+name)
from astra_dev.strategy import portfolio
assert portfolio({'A':(1,2,(),True,True,False)},1,'v')['value']==2
if 'm02_feedback' in sys.argv:
    from astra_dev.m02_feedback import project_feedback
    assert project_feedback({'A':(1,2,(),True,True,False)},1,2,['A'])['status']=='ACCEPT'
"""
        subprocess.run(
            [sys.executable, "-I", "-B", "-c", smoke, *(Path(x).stem for x in modules)],
            cwd=tmp,
            check=True,
        )
        apply("--reverse")
        if any(f.is_file() for f in Path(tmp).rglob("*")):
            raise ValueError("reversal")
    print(
        owner, len(modules), len(patch), hashlib.sha256(patch).hexdigest(), "APPLY_IMPORT_REVERSE"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=["all", *OWNERS, "test"])
    scope = parser.parse_args().scope
    if scope == "test":
        for name in ["all", *OWNERS]:
            exercise(name)
    else:
        sys.stdout.buffer.write(make(scope))
