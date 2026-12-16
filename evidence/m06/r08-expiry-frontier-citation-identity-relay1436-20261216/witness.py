"""M06 scoped DEV witness; no R08 grid or real source used."""
import hashlib
import pathlib
import sys
from dataclasses import dataclass

P = pathlib.Path(__file__).parent
PINS = {
    "strategy.part": "aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4",
    "evidence.part": "f69ed0e52eb2e83efac8e9129be25c50ef8db44a",
    "team.part": "92dc437d382e02aaa49f6432d224ebdc920e6118",
    "expiry_frontier.py": "0b44d906631b39aa740fb6bba8ced8779c5ac67c",
}


def gitsha(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()


print("PYTHON", sys.version.split()[0])
for name, sha in PINS.items():
    raw = (P / name).read_bytes()
    assert gitsha(raw) == sha, (name, gitsha(raw), sha)
    print("PIN", name, sha)
    exec(compile(raw, name, "exec"), globals())

roots = {"a": frozenset({"root-a"}), "b": frozenset({"root-b"})}


def claim(source, version, expiry, family):
    return Claim("synthetic-key", "yes", source, version, True, expiry, family)


def evaluate(claims, now=0, attested=True):
    versions = {c.source: c.version for c in claims}
    return expiry_frontier("synthetic-key", claims, versions, now=now,
                           minimum=2, roots=roots, verified=frozenset(versions),
                           snapshot_attested=attested, running=True)


# A: the short source expires; a different source of its family remains valid.
a = (claim("a-old", "v1", 1, "a"), claim("a-long", "v2", 3, "a"),
     claim("b-long", "v1", 3, "b"))
start, later = evaluate(a), evaluate(a, now=1)
assert start == later
assert start["status"] == "FIXED_SNAPSHOT_ONLY"
assert start["first_loss"] == 3
assert start["current"]["witness"] == start["last_supported_witness"] == ("a", "b")
# Independent fixture oracle: literal expiry schedule, no call into corroborate.
active0 = {"a-old", "a-long", "b-long"}
active1 = {"a-long", "b-long"}
assert {c.source for c in a if c.valid_until > 0} == active0
assert {c.source for c in a if c.valid_until > 1} == active1
assert active0 != active1 and "a-old" not in active1
print("A PASS same_full_result=True first_loss=3 expired=a-old active_after=a-long,b-long")

# B: entirely disjoint source/version identities, same abstract families.
left = (claim("left-a", "left-v", 3, "a"), claim("left-b", "left-v", 3, "b"))
right = (claim("right-a", "right-v", 3, "a"), claim("right-b", "right-v", 3, "b"))
lids = {(c.source, c.version) for c in left}
rids = {(c.source, c.version) for c in right}
assert lids.isdisjoint(rids)
assert {c.source for c in left}.isdisjoint({c.source for c in right})
lo, ro = evaluate(left), evaluate(right)
assert lo == ro
assert lo["status"] == "FIXED_SNAPSHOT_ONLY" and lo["first_loss"] == 3
assert lo["execution_authorized"] is False and lo["promotion"] is False
print("B PASS disjoint_source_version_sets=True same_full_result=True first_loss=3")

# C: diagnostic nested support is not attestation or permission.
unknown = evaluate(left, attested=False)
assert unknown["status"] == "UNKNOWN" and unknown["first_loss"] is None
assert unknown["current"]["status"] == "SUPPORTED"
assert unknown["execution_authorized"] is False and unknown["promotion"] is False
assert unknown["last_supported_witness"] is None
print("C PASS outer=UNKNOWN nested=SUPPORTED first_loss=None execution_authorized=False promotion=False")

for name, sha in PINS.items():
    assert gitsha((P / name).read_bytes()) == sha
print("PASS_SCOPE_M06_EXPIRY_CITATION_IDENTITY 3/3 groups; R08 grid not replayed")
