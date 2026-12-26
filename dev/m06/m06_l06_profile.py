"""Independent metadata-only L06 profile with deterministic, wholly invented text."""
from hashlib import sha1, sha256
import json

LIMIT_LEGACY = 524288
PROFILE = ((9306, 2), (9702, 2), (661023, 2), (13688, 2), (1219, 4), (559, 3), (565, 4))
COUNTS = dict(documents=7, queries=19, matched_terms=7, distinct_matched_lines=7, total_occurrences=28)


def github_blob(raw):
    return sha1(f"blob {len(raw)}".encode("ascii") + b"\0" + raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def documents(profile=PROFILE):
    """Terms differ for every slot; positive hits at the tail force complete reads."""
    manifest, bodies = [], {}
    for i, (count, queries) in enumerate(profile, 1):
        name = f"synthetic/m06-{i}.txt"
        marker = f"ZX{i:02d}-É"
        tail = b" ".join([marker.encode("utf-8")] * i)
        remaining = count - len(tail) - 1
        assert remaining >= 0
        lines, rem = divmod(remaining, 64)
        raw = (b"!" * 63 + b"\n") * lines + b"!" * rem + b"\n" + tail
        assert len(raw) == count
        manifest.append(dict(path=name, blob_oid=github_blob(raw), sha256=sha256(raw).hexdigest(),
                             terms=[marker] + [f"MISSING-{i}-{j}-ß" for j in range(1, queries)]))
        bodies[name] = raw
    return manifest, bodies


def bound_shape(profile=PROFILE):
    files, bodies = documents(profile)
    request = dict(owner="m06-synthetic-owner", recipient="m06-synthetic-recipient",
                   repository="synthetic/l06-metadata-profile", commit="1" * 40,
                   task_id="2" * 64, files=files)
    lease = dict(task_id=request["task_id"], generation=1, attempt_count=1,
                 request_sha256=sha256(canonical(request)).hexdigest(), lease_id="m06-test-lease-only")
    return request, lease, bodies
