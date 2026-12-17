"""M06 · DEV: compare M03's existing D04 receipt on a quarantined copy.

Never open, select or restore a file here. The caller must provide an isolated
copy, an independent anchor source, and a revalidated permission to read it.
This is not a new task receipt, recovery journal, or dispatch mechanism.
"""
from __future__ import annotations

from .core import MAX_BYTES, SAFE_NAME, Store, canonical, digest
from .memory import HEX64, DocumentGrant, pinned_document_from_bytes
from .supervisor import cache_name, task_id as operation_id
from .model import strict_json
from .m06_review import ANCHOR, ReviewError, check_restored_review


ARCHIVE_FIELDS = ANCHOR + ("archive_sha256", "review_sha256")


def _need(ok, code):
    if not ok:
        raise ReviewError(code)


def _observe(current, project, task_id):
    try:
        anchor = strict_json(canonical(current(project, task_id)))
    except Exception:
        raise ReviewError("M06_ARCHIVE_OBSERVATION_UNAVAILABLE") from None
    _need(type(anchor) is dict and anchor.keys() == set(ARCHIVE_FIELDS) | {
        "quarantined", "stop", "authority_current",
        "lease_invalidated", "post_snapshot_effects"}, "M06_ARCHIVE_OBSERVATION")
    _need(anchor["project"] == project and anchor["task_id"] == task_id
          and all(type(anchor[k]) is str and HEX64.fullmatch(anchor[k])
                  for k in ("task_id", "archive_sha256", "review_sha256", "attempt_id")),
          "M06_ARCHIVE_SCOPE")
    _need(anchor["quarantined"] is True, "M06_QUARANTINE_REQUIRED")
    _need(anchor["stop"] is False, "M06_STOP")
    _need(anchor["authority_current"] is True, "M06_NO_CURRENT_AUTHORITY")
    _need(anchor["lease_invalidated"] is True, "M06_UNRECONCILED_LEASE")
    _need(anchor["post_snapshot_effects"] == "RECONCILED", "M06_UNRECONCILED_EFFECTS")
    return anchor


def _version(db):
    return db.total_changes, db.execute("PRAGMA data_version").fetchone()[0]


def _selected(store, project, task_id):
    db = store.db
    row, = db.execute("""
        SELECT t.status, t.owner, t.lease_until, t.capability, t.op, t.input,
               t.source_sha, t.expected, p.stopped AS project_stop, c.stopped AS global_stop
        FROM tasks AS t JOIN projects AS p ON p.id=t.project CROSS JOIN control AS c
        WHERE t.id=? AND t.project=?""", (task_id, project))
    _need(row["project_stop"] == row["global_stop"] == 0, "M06_COPY_STOP")
    _need(row["owner"] is None and row["lease_until"] is None
          and row["status"] == "DONE_VERIFIED", "M06_PENDING_COPY")
    # Recheck the selected operation, not just its archive digest. Opening a
    # Store checked consistency then; a copy may have changed since that check.
    origin = store.provenance(task_id)
    spec = dict(name=origin["source_name"], source_sha=origin["source_sha"], op=row["op"])
    evidence, = db.execute("SELECT evidence FROM receipts WHERE task_id=?", (task_id,))
    local = strict_json(evidence["evidence"])
    _need(row["capability"] == "local" and row["op"] in ("sha256", "line_count")
          and operation_id(project, spec) == task_id and cache_name(spec) == row["input"]
          and row["source_sha"] == local["source_sha256"]
          and row["expected"] == canonical(local["expected"]) == canonical(local["result"])
          and row["op"] == local["op"] and row["input"] == local["input"],
          "M06_COPY_OPERATION")
    last = db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq DESC LIMIT 1",
                      (task_id,)).fetchone()
    _need(last is not None and last[0] == "DONE_VERIFIED", "M06_COPY_NONTERMINAL")
    event, = db.execute("""SELECT seq, detail FROM events
        WHERE task_id=? AND kind='D04_FIXTURE_REVIEWED'""", (task_id,))
    # A resumed bit is not evidence that an intervening stop was reconciled.
    # No unrelated project detail is returned from the aggregate.
    stopped = db.execute("""
        SELECT EXISTS(SELECT 1 FROM events WHERE seq>? AND kind='STOP'
          AND CASE WHEN NOT json_valid(detail) THEN 1
                   WHEN json_type(detail,'$.project') IS NOT 'text' THEN 1
                   WHEN detail != json_object('project', json_extract(detail,'$.project')) THEN 1
                   WHEN NOT EXISTS(SELECT 1 FROM projects AS valid
                                   WHERE valid.id=json_extract(detail,'$.project')) THEN 1
                   ELSE json_extract(detail,'$.project')=? END)""", (event["seq"], project)).fetchone()[0]
    _need(not stopped, "M06_STOP_AFTER_REVIEW")
    return strict_json(event["detail"])


def _recount(handoff, sources, brief, minimum):
    """Independent literal check on the supplied bytes, not a new source read.

    Group by bytes, not path or repository order. Do not query an unrequested
    source even though its bytes are present in the retained set.
    """
    plan = {obs["path"]: obs["find_many"] for obs in handoff["observations"]
            if "find_many" in obs}
    terms = list(dict.fromkeys(q for queries in plan.values() for q in queries))
    groups = set(sources.values())
    _need(type(minimum) is int and 1 <= minimum <= len(sources)
          and type(brief["distinct_contents"]) is int and brief["distinct_contents"] == len(groups)
          and [f["query"] for f in brief["findings"]] == terms, "M06_BASELINE_PLAN")
    for item in brief["findings"]:
        q = item["query"]
        positive, negative, missing, counts = [], [], [], []
        for source in handoff["sources"]:
            path = source["path"]
            if q not in plan.get(path, ()):
                missing.append(path)
                continue
            needle = q.encode()
            hits = [n for n, line in enumerate(sources[path].split(b"\n"), start=1)
                    if needle in line]
            if hits:
                ref = item["references"][len(positive)]
                shown, omitted = ref["lines_shown"], ref["lines_omitted"]
                _need(type(shown) is list and all(type(n) is int for n in shown)
                      and shown == sorted(set(shown)) and set(shown).issubset(hits)
                      and type(omitted) is int and omitted == len(hits) - len(shown)
                      and ref["blob"] == source["blob"]
                      and ref["source_sha256"] == source["text_sha256"], "M06_BASELINE_LINES")
                positive.append(path)
                counts.append([path, len(hits)])
            else:
                negative.append(path)
        # For each distinct content either a positive was seen, no result
        # is known, or at least one requested path ruled it out.
        low = len({sources[p] for p in positive})
        high = len(groups - {sources[p] for p in negative})
        verdict = "MET" if low >= minimum else ("BELOW" if high < minimum else "UNKNOWN")
        actual = [[r["path"], r["matching_lines"]] for r in item["references"]]
        _need(canonical([positive, negative, missing, counts, low, high, verdict]) ==
              canonical([item["matching_paths"], item["absent_paths"], item["not_requested_paths"],
                         actual, item["lower_bound"], item["upper_bound"], item["verdict"]]),
              "M06_BASELINE_FINDING")


def _baseline(db, detail, retained):
    """Require the complete original DEV comparison bundle, not only digests."""
    _need(type(retained) is dict and retained.keys() == {
        "sources", "consultation", "brief", "brief_html"}, "M06_BASELINE_REQUIRED")
    handoff = detail["handoff"]
    record, = db.execute("""SELECT detail FROM events
        WHERE task_id=? AND kind='D04_FIXTURE_RENDERED'""", (handoff["task_id"],))
    rendered = strict_json(record[0])
    _need(rendered["compare_all"] is True, "M06_COMPARISON_REQUIRED")
    for field, sha in (("consultation", "html_sha256"), ("brief_html", "brief_html_sha256"),
                       ("brief", "brief_sha256")):
        raw = retained[field]
        _need(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES
              and digest(raw) == rendered[sha], "M06_BASELINE_RENDER")
    _need(len(retained["consultation"]) == rendered["html_bytes"], "M06_BASELINE_SIZE")
    brief = strict_json(retained["brief"].decode())
    _need(brief["authority_granted"] is False and brief["task_finish"] == "NOT_EXECUTED"
          and brief["semantic_claim"] == brief["independence"] == "UNKNOWN"
          and brief["commit"] == handoff["commit"]
          and brief["review_sha256"] == detail["review_sha256"]
          and canonical(brief["minimum_distinct_contents"]) == canonical(rendered["minimum_contents"])
          and all(canonical(brief[k]) == canonical(detail["expected"][k]) for k in (
              "attempt_id", "request_digest", "objective_version", "profiled_fence_sha256",
              "project", "task_id")), "M06_BASELINE_BRIEF")
    pairs = tuple((r["path"], r["blob"]) for r in handoff["sources"])
    grant = DocumentGrant(handoff["project"], handoff["commit"], pairs)
    sources = retained["sources"]
    _need(type(sources) is dict and sources.keys() == dict(pairs).keys(), "M06_BASELINE_SOURCES")
    sources = sources.copy()
    for r in handoff["sources"]:
        doc = pinned_document_from_bytes(grant, r["path"], r["blob"], sources[r["path"]])
        _need(doc.sha256 == r["text_sha256"], "M06_BASELINE_SOURCE")
    _recount(handoff, sources, brief, rendered["minimum_contents"])


def compare_quarantined_copy(store, *, project, task_id, current, retained=None):
    """Match the M03 archive and M06 review against a separate fresh observation.

    current(project, task_id) reads a separately retained record plus the
    effective STOP, current right, old-lease invalidation and effect status.
    Do not implement it by reading the copy or echoing the archived record.
    retained is optional. If provided it must contain the complete, separately
    held synthetic source set and original rendered comparison bytes, whose
    inspection the current authority must also cover. No data are returned.
    No successful comparison gives permission to resume, replay or dispatch.
    """
    _need(type(project) is str and SAFE_NAME.fullmatch(project)
          and type(task_id) is str and HEX64.fullmatch(task_id), "M06_ARCHIVE_SCOPE")
    before = _observe(current, project, task_id)
    try:
        from .document_service import read_fixture_receipt
    except ImportError:
        raise ReviewError("M06_ARCHIVE_READER_REQUIRED") from None
    try:
        _need(type(store) is Store and store._created_here is False, "M06_QUARANTINE_REQUIRED")
        store._scope_file_guard()
        db = store.db
        _need(not db.in_transaction, "M06_COPY_BUSY")
        version = _version(db)
        detail = _selected(store, project, task_id)
        stored = read_fixture_receipt(store, task_id, expected_anchor=before["archive_sha256"])
        _need(stored["status"] == "DEV_ARCHIVE_MATCH_ONLY"
              and stored["authority_granted"] is False
              and stored["resume_allowed"] is False and stored["replay_allowed"] is False
              and all(stored[k] == before[k] for k in ("archive_sha256", "review_sha256",
                                                        "attempt_id")), "M06_ARCHIVE_DRIFT")
        _need(detail["review_sha256"] == before["review_sha256"]
              and canonical(detail["expected"]) == canonical({k: before[k] for k in ANCHOR}),
              "M06_ARCHIVE_LINEAGE")

        if retained is not None:
            _need(type(retained) is dict and type(retained.get("sources")) is dict,
                  "M06_BASELINE_REQUIRED")
            original = {**retained, "sources": retained["sources"].copy()}
            _baseline(db, detail, original)

        def observation():
            now = strict_json(canonical(current(project, task_id)))
            if now["quarantined"] is not True or now["archive_sha256"] != before["archive_sha256"]:
                return None
            return {k: v for k, v in now.items() if k not in ("quarantined", "archive_sha256")}

        match = check_restored_review(detail["review"], handoff=detail["handoff"], current=observation)
        store._scope_file_guard()
        _need(not db.in_transaction and _version(db) == version, "M06_COPY_CHANGED")
        if retained is not None:
            _need(retained == original, "M06_RETAINED_CHANGED")
            match["retained"] = "DEV_SOURCE_RENDER_AND_COUNTS_MATCH"
        return match
    except ReviewError:
        raise
    except Exception:
        raise ReviewError("M06_COPY_UNVERIFIED") from None
