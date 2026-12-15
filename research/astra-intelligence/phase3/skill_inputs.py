"""Pinned DEV fixtures and R08 connectors. Never install a skill."""
import base64
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(x) for x in (HERE, HERE.parent / "phase2", HERE.parent)]
from pins import MAIN, module, source, verify

R08 = "629b1396731e30737664c5b04a5adcf6970b4e22"
R08_DIR = "evidence/r08/f29-frozen-pair-20261214/"
M06 = "40f3b5b9136cbcce03728f99a74cb5ed9c11b103"
SKILL = "m06-receipt-verification"


def candidate():
    return source(M06, "evidence/m06/relay-coverage-reuse-dev-20261213/"
                  "receipt-skill-native-candidate/SKILL.md",
                  "486d74b7c5712d8c886bd9a8dfe87f3d5599a795")


def anchor(name, blob, key, pin):
    raw = source(R08, R08_DIR+name+"_RECEIPT.md", blob)
    (encoded,) = [row for row in raw.splitlines() if row.startswith(b"H4sI")]
    files = json.loads(gzip.decompress(base64.b64decode(encoded, validate=True)))
    return verify(files[key].encode(), pin)


def r08():
    binder = anchor("PACKAGE_SECTION", "6f4e53464f60ec9573ebb549d1db7f9b9cf7ff6d",
                    "bind_package.py", "27ede347387fc695a8db1efef51c8d8ef5ddc220")
    patch = anchor("RESIDUAL_PAYLOAD", "68c67c99fbc5be4e944f54d93cfaad49c0da2cae",
                   "residual.diff", "1b57d256765d382d35d662f96163a57634e00aac")
    original = verify((HERE.parent/"phase2/astra2/protocol.py").read_bytes(),
                      "b3270c0dd1f0bff9774deaa837e0c74cf6bcf1bf")
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp)/"protocol.py"
        dst.write_bytes(original)
        diff = b"--- a/protocol.py\n+++ b/protocol.py\n"+patch.split(b"\n",2)[2]
        for mode in (["--check"], [], ["--reverse","--check"], ["--reverse"]):
            subprocess.run(["git","apply",*mode,"-"], cwd=tmp, input=diff, check=True)
            if not mode:
                patched = dst.read_bytes()
        if dst.read_bytes() != original:
            raise ValueError("unrestored preamble")
    return (module("r08_package", binder).check_package_section,
            module("astra2.r08_protocol", patched).skill_preamble)


def m01():
    return module("m01_context", source(MAIN, "tools/m01_context_fixture.py",
                                         "94da930fb3309f0c519a1ac98956c6e187deac37"))
