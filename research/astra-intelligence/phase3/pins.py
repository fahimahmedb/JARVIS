"""Read exact source objects in this private clone. No implicit downloads."""
import hashlib
from pathlib import Path
import subprocess
import sys
import types

ROOT = Path(__file__).resolve().parent
M02 = "b3152bbf0bcb2476e993c78fc39d2c3bcfd14084"
ADAPTER = "evidence/oracle/reuse/m02-dedicated-model-20261213/native-response-adapter/"
MAIN = "d8e3a3b80f979d3db49741bd7862a57bf6addaab"


def verify(raw, pin):
    actual = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    if actual != pin:
        raise ValueError(f"Git object differs: {actual} != {pin}")
    return raw


def source(commit, path, pin):
    return verify(subprocess.check_output(
        ["git", "--no-lazy-fetch", "show", f"{commit}:{path}"], cwd=ROOT), pin)


def module(name, raw):
    mod = types.ModuleType(name)
    mod.__package__ = name.rpartition(".")[0]
    if name in sys.modules:
        if getattr(sys.modules[name], "_exact_bytes", None) != raw:
            raise RuntimeError(f"refuse shadowed import {name}")
        return sys.modules[name]
    mod._exact_bytes = raw
    sys.modules[name] = mod
    try:
        exec(compile(raw, name + ".py", "exec"), vars(mod))
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return mod


def m02_wire():
    for name, pin in (
        ("m02_native_response", "8564f7df04477ea42a623f1316e2ffe04da4de4f"),
        ("m02_feedback_exchange", "4043b3bf05489b27295e59bae471bf7ab9ae1ecf"),
    ):
        result = module(name, source(M02, ADAPTER + name + ".py", pin))
    return result


def m02_projection():
    text = (ROOT.parent / "fixtures" / "m02-feedback-7678932841.py.txt").read_bytes()
    return module("projection", verify(text, "ce0bde15e9ff7978df3e62187439d58a0082f313")).project_feedback
