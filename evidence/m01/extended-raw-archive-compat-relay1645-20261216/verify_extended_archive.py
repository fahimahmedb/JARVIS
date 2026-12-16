"""Offline M01 evidence witness, no host/runtime/production interaction.

In a private scratch, place the pinned files named in PINS and this script.
Run python3 -I -B verify_extended_archive.py. The only written data is a
temporary merged corpus, removed by TemporaryDirectory.
"""
import collections
import copy
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

PINS = {
    "baseline.py": "1bb616f6c6a6cd55fd7ea6dad94b5f5a0d3869e2",
    "candidate.py": "c11ad46e069f4a86eb1503bdb037d0ad9f0396b2",
    "archive.jsonl": "ce22ad50dd12de6dc63dbd58715d82857f94c5cd",
    "community-diag64k-m01-snapshot.json": "0e0975b46fc4621166a139e6efd9a49f835c0245",
    "devpair-compact-m01-snapshot.json": "f3b85b1254b3da73748e2523b5493305df43622c",
    "native-exclusive-arm-m01-snapshot.json": "d2a815749b570412f74d5127ffbf0806319ae6fd",
    "native-prefix-m01-snapshot.json": "71269a8c96ffdfbfd635c40876ef80f2769d1368",
    "native-prefix-one-m01-snapshot.json": "069f96a4e354b82e6b757d9c39a263454f137b57",
    "pilot-decision8k-m01-snapshot.json": "ef3d63340c5893171baa8718daca94b10d4f3ea3",
}
COMPOSED_BLOB = "db2ed3c591fee38b6ec5bed1ce2cb0cc2cbde77b"
# Prior independent IO receipt f37b4245af820cceae8f83b793f4dfeb3b65d855.
EXPECTED = {
    "7dd396c9b3804b31815055d6d6dd1bfc": (2, 45032866553, 134197248, 33636352),
    "55ece8ee2328428a8ca91cc25eafff04": (2, 79423533845, 142462976, 90112),
    "1537f3fd1f02499683280f0f9fc14e90": (10, 119957432784, 164098048, 33660928),
    "415cd5cb0a6042f6bddf07231c3c0298": (3, 64557869021, 259084288, 14454784),
    "2c2406791cf54e088954ff7a3b0ba87a": (4, 15334423463, 2666496, 23425024),
    "85083c0aa7b340f0bdaf37840ee8062e": (1, None, None, None),
    "cfe1327297e04f2a9b2aeb7691e7469a": (1, None, None, None),
    "812c7c3054854772a8640c04382d8ebb": (1, None, None, None),
    "be0d23be360d4cc2a7aafc140680d356": (1, None, None, None),
}

def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

def point(raw):
    row = json.loads(raw)
    if row.get("schema") == "m01-cgroup-snapshot-v1":
        inv, mono, values = row["invocation_id"], row["end_monotonic_ns"], row["values"]
    else:
        assert "schema" not in row
        inv, mono, values = row["properties"]["InvocationID"], row["monotonic_ns"], row["cgroup"]
    devices = {}
    for line in values["io.stat"].splitlines():
        device, *fields = line.split()
        assert device not in devices
        devices[device] = {k: int(v) for k, v in (x.split("=", 1) for x in fields)}
    assert devices and all({"rbytes", "wbytes"} <= set(d) for d in devices.values())
    return row["unit"], inv, int(mono), devices

def delta(points, field):
    if len(points) == 1:
        return None, None
    pieces = []
    for (a_t, a), (b_t, b) in zip(points, points[1:]):
        assert b_t > a_t and a.keys() == b.keys()
        diffs = [b[d][field] - a[d][field] for d in a]
        assert all(v >= 0 for v in diffs)
        pieces.append(sum(diffs))
    return sum(pieces), pieces[-1]

def main():
    root = pathlib.Path(__file__).resolve().parent
    data = {}
    for name, pin in PINS.items():
        data[name] = (root / name).read_bytes()
        assert blob(data[name]) == pin, name
        print("PIN", name, pin, len(data[name]), flush=True)
    records = data["archive.jsonl"].splitlines()
    assert len(records) == 19
    records += [data[name].rstrip() for name in PINS if name.endswith("-snapshot.json")]
    records.sort(key=lambda raw: point(raw)[2])
    raw = b"\n".join(records) + b"\n"
    assert len(raw) == 72352 and blob(raw) == COMPOSED_BLOB
    print("COMPOSITION", len(raw), blob(raw), len(records), flush=True)
    groups = collections.defaultdict(list)
    for record in records:
        unit, inv, mono, devices = point(record)
        groups[(unit, inv)].append((mono, devices))
    assert len(groups) == 9 and set(i for _, i in groups) == set(EXPECTED)
    assert sum(len(v) for v in groups.values()) == 25
    with tempfile.TemporaryDirectory(prefix="extended-", dir=root) as tmp:
        target = pathlib.Path(tmp) / "composed.jsonl"
        target.write_bytes(raw)

        def cli(name, *flags):
            p = subprocess.run(
                [sys.executable, "-I", "-B", str(root / name), str(target), *flags],
                cwd=root, env={"PATH": "/usr/bin:/bin", "HOME": str(root), "TMPDIR": tmp, "LC_ALL": "C"},
                capture_output=True, timeout=15,
            )
            print("CLI", name, list(flags), p.returncode,
                  hashlib.sha256(p.stdout).hexdigest(), len(p.stderr), flush=True)
            assert p.returncode == 0 and not p.stderr
            return p.stdout

        bj, cj = cli("baseline.py", "--json"), cli("candidate.py", "--json")
        bm, cm = cli("baseline.py"), cli("candidate.py")
        assert bj == cj and bm == cm
        ej, em = cli("candidate.py", "--json", "--include-write"), cli("candidate.py", "--include-write")
        base, extended = json.loads(bj), json.loads(ej)
        assert base["qualified"] is False and extended["qualified"] is False
        projection = copy.deepcopy(extended)
        assert len(extended["runs"]) == 9
        md = em.decode("utf-8").splitlines()
        assert sum("Écriture disque (Mio)" in line for line in md) == 1
        singles = 0
        for run, projected in zip(extended["runs"], projection["runs"]):
            key = (run["unit"], run["invocation_id"])
            points = groups[key]
            expected = EXPECTED[key[1]]
            r, lr = delta(points, "rbytes")
            w, lw = delta(points, "wbytes")
            ns = None if len(points) == 1 else points[-1][0] - points[0][0]
            assert (len(points), ns, r, w) == expected
            assert run["samples"] == len(points)
            if len(points) == 1:
                singles += 1
                assert run["observed_interval"] is None and run["latest_interval"] is None
            else:
                for name, read, write in (("observed_interval", r, w), ("latest_interval", lr, lw)):
                    assert run[name]["read_bytes"] == read and run[name]["write_bytes"] == write
                    del projected[name]["write_bytes"]
                assert run["observed_interval"]["elapsed_ns"] == ns
            matches = [line for line in md if line.startswith("| " + key[0] + " | " + key[1] + " |")
                       and len(line.strip("|").split("|")) == 9]
            assert len(matches) == 1
            rendered = "UNKNOWN" if w is None else f"{w/2**20:.3f}"
            assert matches[0].strip("|").split("|")[6].strip() == rendered
            print("MATCH", key[1], "samples", len(points), "ns", ns,
                  "read", r, "write", w, "latest_read", lr, "latest_write", lw, flush=True)
        assert singles == 4 and projection == base
        print("PASS_DEFAULT_PARITY_AND_EXTENDED_PROJECTION")
        print("PASS_5_WINDOWS_4_SINGLETON_UNKNOWN")
    assert not pathlib.Path(tmp).exists()
    print("PASS_SCOPE_M01_EXTENDED_RAW_ARCHIVE_COMPATIBILITY", flush=True)

if __name__ == "__main__":
    main()
