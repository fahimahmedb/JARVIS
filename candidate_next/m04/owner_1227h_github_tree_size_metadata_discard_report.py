#!/usr/bin/env python3
"""Report of Git tree size metadata discarded by the real contract
``GitHubDocumentReader._discard_size_metadata`` (jarvis/github_document.py).

Diagnostic (read from the versioned source)
------------------------------------------
A Git tree object binds only ``mode``, ``path`` and the child object id.  The
``size`` field served next to a tree entry is metadata the tree hash does not
bind.  The reader freezes that value as examined metadata; a size becomes a
verified blob size only once a blob object was fetched and its decoded content
length matches.  When a size check fails, ``_discard_size_metadata`` drops the
observed cached mapping so a later explicit request refetches fresh metadata
(no retry, no budget reset, identity guard on the observed mapping).

Isolation
---------
* Every Git object (commit, tree, blob) is computed in memory with the same
  hashing rules the versioned reader applies, so its identity checks really
  pass on the synthetic fixtures.
* The injected transport answers only ``repos/<repo>/git/...`` endpoints from
  memory: no GitHub call, no network, no real repository, no file, no secret.
* Discard events are produced by the unmodified class function
  ``GitHubDocumentReader._discard_size_metadata``.  An observer wrapper only
  snapshots cache counters before/after each call and records the mapping it
  was handed; it never performs a discard itself.

Report distinction
------------------
For every entry of every discarded mapping: ``examined_metadata`` (size served
by the tree, untrusted) versus ``verified_blob`` (size evidenced by a fetched,
self-consistent blob object).  A size coming from a tree alone is never
reported as verified.

Executable: ``python3 owner_1227h_github_tree_size_metadata_discard_report.py``
prints the JSON report and exits non-zero if an invariant is violated.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import re
import sys
import types
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from jarvis.core import MAX_BYTES, Refusal
from jarvis.github_document import GitHubDocumentReader
from jarvis.memory import DocumentGrant

CONTRACT = "jarvis.github_document.GitHubDocumentReader._discard_size_metadata"
CONTRACT_FUNCTION = GitHubDocumentReader._discard_size_metadata
DEFAULT_REPO = "acme/jarvis-fixture"
PROJECT = "m04-fixture"
TREE_HASH_BINDING = "TREE_HASH_BINDS_NAME_MODE_TYPE_OID_ONLY"
_OBJECT_ENDPOINT = re.compile(r"(commits|trees|blobs)/([0-9a-f]{40})\Z")
_NO_BLOB_EVIDENCE = "no blob object was fetched for this entry; a tree entry alone cannot verify a size"
_INCONSISTENT_BLOB = "fetched blob object is not self-consistent: served_size={served} decoded_length={decoded}"


def git_object_id(kind: str, data: bytes) -> str:
    """Git SHA-1 identity of one object (same rule the reader verifies)."""
    header = ("%s %d" % (kind, len(data))).encode("ascii") + b"\x00"
    return hashlib.sha1(header + data).hexdigest()


def tree_object_id(entries) -> str:
    """Tree identity using the exact canonicalisation of GitHubDocumentReader._tree."""
    raw = []
    for entry in entries:
        name, mode, kind, sha = entry["path"], entry["mode"], entry["type"], entry["sha"]
        encoded = name.encode("utf-8")
        key = encoded + (b"/" if kind == "tree" else b"")
        part = mode.lstrip("0").encode("ascii") + b" " + encoded + b"\x00" + bytes.fromhex(sha)
        raw.append((key, part))
    data = b"".join(part for _, part in sorted(raw))
    return hashlib.sha1(b"tree " + str(len(data)).encode("ascii") + b"\x00" + data).hexdigest()


def blob_entry(path, sha, size):
    return {"path": path, "mode": "100644", "type": "blob", "sha": sha, "size": size}


class SyntheticGitTransport:
    """In-memory Git Data GET transport: no network, no fallback, no file."""

    def __init__(self, repo=DEFAULT_REPO):
        self.repo = repo
        self.commits = {}
        self.trees = {}
        self.blobs = {}
        self.head_commit = None
        self.calls = []
        self.blob_evidence = {}

    def add_blob(self, data, *, served_size=None):
        oid = git_object_id("blob", data)
        size = len(data) if served_size is None else served_size
        self.blobs[oid] = {"sha": oid, "size": size, "encoding": "base64",
                           "content": base64.b64encode(data).decode("ascii")}
        return oid

    def add_tree(self, entries):
        oid = tree_object_id(entries)
        self.trees[oid] = {"sha": oid, "truncated": False,
                           "tree": [dict(entry) for entry in entries]}
        return oid

    def add_commit(self, tree_oid):
        commit = git_object_id("commit", b"synthetic fixture commit\n")
        self.commits[commit] = {"sha": commit, "tree": {"sha": tree_oid}}
        self.head_commit = commit
        return commit

    def grant(self, sources):
        return DocumentGrant(project=PROJECT, commit=self.head_commit,
                             sources=tuple(sources))

    def _record_blob_evidence(self, oid, obj):
        content = obj.get("content")
        decoded = None
        if isinstance(content, str):
            try:
                decoded = len(base64.b64decode(content.replace("\n", "").replace("\r", ""),
                                                validate=True))
            except (ValueError, UnicodeError):
                decoded = None
        size = obj.get("size")
        consistent = (obj.get("sha") == oid and type(size) is int
                      and 0 <= size and decoded == size)
        self.blob_evidence[oid] = {
            "fetched": True,
            "served_size": size if type(size) is int else None,
            "decoded_length": decoded,
            "self_consistent": bool(consistent),
            "verified_size": size if consistent else None,
        }

    def __call__(self, endpoint):
        prefix = "repos/" + self.repo + "/git/"
        if not isinstance(endpoint, str) or not endpoint.startswith(prefix):
            raise Refusal("SYNTHETIC_TRANSPORT_SCOPE")
        self.calls.append(endpoint)
        suffix = endpoint[len(prefix):]
        if suffix == "ref/heads/main":
            if self.head_commit is None:
                raise Refusal("SYNTHETIC_TRANSPORT_OBJECT_MISSING")
            return {"ref": "refs/heads/main",
                    "object": {"type": "commit", "sha": self.head_commit}}
        match = _OBJECT_ENDPOINT.fullmatch(suffix)
        if match is None:
            raise Refusal("SYNTHETIC_TRANSPORT_UNKNOWN_ENDPOINT")
        kind, oid = match.group(1), match.group(2)
        if kind == "commits":
            obj = self.commits.get(oid)
        elif kind == "trees":
            obj = self.trees.get(oid)
        else:
            obj = self.blobs.get(oid)
            if obj is not None:
                self._record_blob_evidence(oid, obj)
        if obj is None:
            raise Refusal("SYNTHETIC_TRANSPORT_OBJECT_MISSING")
        return copy.deepcopy(obj)


class DiscardObserver:
    """Records calls made to the real contract; it never discards anything."""

    def __init__(self):
        self.events = []
        self._pending = []

    def take(self):
        taken, self._pending = self._pending, []
        self.events.extend(taken)
        return taken


def install_discard_observer(reader):
    """Wrap the instance attribute, delegating every call to the real class function."""
    observer = DiscardObserver()

    def wrapper(self, oid, entries):
        before = (len(self._tree_cache), self._cached_entries, self._cached_bytes)
        identity = oid in self._tree_cache and self._tree_cache[oid][0] is entries
        recorded = self._tree_cache[oid] if identity else None
        CONTRACT_FUNCTION(self, oid, entries)
        after = (len(self._tree_cache), self._cached_entries, self._cached_bytes)
        observer._pending.append({
            "tree_oid": oid,
            "cache_verified_trees": bool(self._cache_verified_trees),
            "mapping_identity": ("OBSERVED_CACHED_MAPPING" if identity
                                 else "STALE_OR_ABSENT_MAPPING"),
            "mapping_discarded": after != before,
            "recorded_entry_count": recorded[1] if recorded else 0,
            "recorded_bytes": recorded[2] if recorded else 0,
            "cache_before": before,
            "cache_after": after,
            "entries": dict(entries),
        })

    reader._discard_size_metadata = types.MethodType(wrapper, reader)
    return observer


def cache_state(reader):
    return {"trees": sorted(reader._tree_cache),
            "entries": reader._cached_entries,
            "bytes": reader._cached_bytes}


def entry_facts(name, frozen_entry, served_entry, transport):
    """One discarded entry: examined tree metadata versus verified blob size."""
    raw_served = served_entry.get("size") if served_entry else None
    examined = frozen_entry.get("size")
    examined = examined if type(examined) is int else None
    usable = examined if (examined is not None and 0 <= examined <= MAX_BYTES) else None
    sha = frozen_entry.get("sha")
    evidence = transport.blob_evidence.get(sha)
    verified = evidence["verified_size"] if evidence else None
    if evidence and evidence["self_consistent"]:
        text = ("synthetic blob object fetched for {sha}: sha matched and decoded "
                "length {decoded} equals served size {served}").format(
                    sha=sha, decoded=evidence["decoded_length"], served=evidence["served_size"])
    elif evidence:
        text = "synthetic blob object fetched for {sha} but {detail}".format(
            sha=sha, detail=_INCONSISTENT_BLOB.format(
                served=evidence["served_size"], decoded=evidence["decoded_length"]))
    else:
        text = _NO_BLOB_EVIDENCE
    return {
        "path": name,
        "mode": frozen_entry.get("mode"),
        "type": frozen_entry.get("type"),
        "blob": sha,
        "examined_metadata": {
            "served_in_tree": raw_served,
            "examined_in_mapping": examined,
            "usable_size": usable,
            "state": "EXAMINED_UNTRUSTED" if usable is not None else "NOT_USABLE_BY_READER",
            "binding": TREE_HASH_BINDING,
        },
        "verified_blob": {
            "size": verified,
            "state": ("VERIFIED_FROM_BLOB_OBJECT" if verified is not None
                      else "NOT_VERIFIED"),
            "evidence_recorded": evidence is not None,
            "matches_examined_metadata": (None if verified is None or usable is None
                                          else verified == usable),
            "evidence": text,
        },
    }


def event_report(event, transport):
    oid = event["tree_oid"]
    served = transport.trees.get(oid)
    served_by_path = ({entry.get("path"): entry for entry in served["tree"]}
                      if served else {})
    facts = [entry_facts(name, event["entries"][name], served_by_path.get(name), transport)
             for name in sorted(event["entries"])]
    before, after = event["cache_before"], event["cache_after"]
    return {
        "tree_oid": oid,
        "cache_verified_trees": event["cache_verified_trees"],
        "mapping_identity": event["mapping_identity"],
        "mapping_discarded": event["mapping_discarded"],
        "cache_trees_delta": after[0] - before[0],
        "cache_entries_delta": after[1] - before[1],
        "cache_bytes_delta": after[2] - before[2],
        "recorded_entry_count": event["recorded_entry_count"],
        "recorded_bytes": event["recorded_bytes"],
        "entries": facts,
    }


def _run_read(reader, observer, grant, path):
    outcome = {"path": path}
    try:
        doc = reader.read_document(grant, path)
        outcome["outcome"] = "DOCUMENT_READ"
        outcome["size"] = doc.size
        outcome["blob"] = doc.blob
    except Refusal as exc:
        outcome["outcome"] = "REFUSAL:" + str(exc)
    outcome["discard_events"] = []
    return outcome


def run_scenario(scenario_id, builder, *, cache_verified_trees=True):
    """Run one synthetic read journey through the real reader."""
    transport = SyntheticGitTransport()
    grant, reads = builder(transport)
    reader = GitHubDocumentReader(DEFAULT_REPO, PROJECT, transport,
                                   cache_verified_trees=cache_verified_trees)
    observer = install_discard_observer(reader)
    outcomes = []
    for path in reads:
        outcome = _run_read(reader, observer, grant, path)
        events = observer.take()
        outcome["discard_events"] = [event_report(ev, transport) for ev in events]
        outcomes.append(outcome)
    return {
        "id": scenario_id,
        "cache_verified_trees": cache_verified_trees,
        "reads": outcomes,
        "discard_events": [ev for outcome in outcomes for ev in outcome["discard_events"]],
        "cache_after": cache_state(reader),
        "transport_calls": len(transport.calls),
        "unique_endpoints": sorted(set(transport.calls)),
    }


def _contract_probes():
    """Direct, fixture-only probes of the contract identity and no-op guards."""
    transport = SyntheticGitTransport()
    blob = transport.add_blob(b"alpha")
    oid = transport.add_tree([blob_entry("a.txt", blob, 5)])
    transport.add_commit(oid)
    probes = []

    def one(label, reader, observer, call):
        call(reader)
        events = observer.take()
        if len(events) != 1:
            raise RuntimeError("probe %s produced %d contract calls" % (label, len(events)))
        return {"probe": label, "event": event_report(events[0], transport),
                "cache_after": cache_state(reader)}

    reader = GitHubDocumentReader(DEFAULT_REPO, PROJECT, transport, cache_verified_trees=True)
    observer = install_discard_observer(reader)
    cached = reader._tree(oid)
    probes.append(one("stale_mapping_copy_is_not_discarded", reader, observer,
                       lambda r: r._discard_size_metadata(oid, dict(cached))))
    probes.append(one("unknown_tree_oid_is_not_discarded", reader, observer,
                       lambda r: r._discard_size_metadata("0" * 40, cached)))
    probes.append(one("observed_cached_mapping_is_discarded", reader, observer,
                       lambda r: r._discard_size_metadata(oid, cached)))

    uncached_reader = GitHubDocumentReader(DEFAULT_REPO, PROJECT, transport,
                                            cache_verified_trees=False)
    uncached_observer = install_discard_observer(uncached_reader)
    uncached_entries = uncached_reader._tree(oid)
    probes.append(one("cache_disabled_is_a_noop", uncached_reader, uncached_observer,
                       lambda r: r._discard_size_metadata(oid, uncached_entries)))
    return probes, transport


def scenario_oversized_tree_size(transport):
    """A tree entry whose served size is above MAX_BYTES: refused before any blob GET."""
    blob = transport.add_blob(b"huge payload")
    tree = transport.add_tree([blob_entry("huge.bin", blob, MAX_BYTES + 1)])
    transport.add_commit(tree)
    return transport.grant((("huge.bin", blob),)), ["huge.bin"]


def scenario_blob_contradicts_tree_size(transport):
    """Tree metadata says 10, the fetched blob object proves 6."""
    blob = transport.add_blob(b"hello\n")
    tree = transport.add_tree([blob_entry("doc.txt", blob, 10)])
    transport.add_commit(tree)
    return transport.grant((("doc.txt", blob),)), ["doc.txt"]


def scenario_content_length_contradicts_size(transport):
    """Blob object claims 6 bytes but decodes to 5: fetched, yet never verified."""
    blob = transport.add_blob(b"hello", served_size=6)
    tree = transport.add_tree([blob_entry("doc.txt", blob, 6)])
    transport.add_commit(tree)
    return transport.grant((("doc.txt", blob),)), ["doc.txt"]


def scenario_verified_sibling_then_discard(transport):
    """good.txt verified first, then the oversized sibling discards the whole mapping."""
    good = transport.add_blob(b"alpha")
    huge = transport.add_blob(b"huge payload")
    tree = transport.add_tree([blob_entry("good.txt", good, 5),
                               blob_entry("huge.bin", huge, MAX_BYTES + 1)])
    transport.add_commit(tree)
    return transport.grant((("good.txt", good), ("huge.bin", huge),)), ["good.txt", "huge.bin"]


def scenario_nested_parent_only(transport):
    """Only the immediate parent tree metadata is discarded; the root mapping stays."""
    blob = transport.add_blob(b"huge payload")
    subtree = transport.add_tree([blob_entry("huge.bin", blob, MAX_BYTES + 1)])
    root = transport.add_tree([{"path": "sub", "mode": "040000", "type": "tree",
                                "sha": subtree}])
    transport.add_commit(root)
    return transport.grant((("sub/huge.bin", blob),)), ["sub/huge.bin"]


DEFAULT_SCENARIOS = (
    ("tree_size_over_limit", scenario_oversized_tree_size, True),
    ("tree_size_contradicted_by_blob", scenario_blob_contradicts_tree_size, True),
    ("blob_content_length_contradicts_size", scenario_content_length_contradicts_size, True),
    ("verified_sibling_then_discard", scenario_verified_sibling_then_discard, True),
    ("nested_parent_tree_only", scenario_nested_parent_only, True),
    ("cache_disabled_no_discard", scenario_oversized_tree_size, False),
)


def all_reported_entries(report):
    entries = []
    for scenario in report["scenarios"]:
        for event in scenario["discard_events"]:
            entries.extend(event["entries"])
    for probe in report["contract_probes"]:
        entries.extend(probe["event"]["entries"])
    return entries


def build_report(*, scenarios=None, probes=True):
    """Build the whole report from synthetic fixtures only."""
    specs = DEFAULT_SCENARIOS if scenarios is None else scenarios
    scenario_reports = []
    endpoints = set()
    calls = 0
    for spec in specs:
        scenario_id, builder = spec[0], spec[1]
        cache_flag = spec[2] if len(spec) > 2 else True
        built = run_scenario(scenario_id, builder, cache_verified_trees=cache_flag)
        scenario_reports.append(built)
        endpoints.update(built["unique_endpoints"])
        calls += built["transport_calls"]

    probe_reports = []
    if probes:
        probe_reports, probe_transport = _contract_probes()
        endpoints.update(set(probe_transport.calls))
        calls += len(probe_transport.calls)

    entries = all_reported_entries({
        "scenarios": scenario_reports, "contract_probes": probe_reports})
    events = [event for scenario in scenario_reports for event in scenario["discard_events"]]
    probe_events = [probe["event"] for probe in probe_reports]
    verified = [entry for entry in entries
                if entry["verified_blob"]["size"] is not None]
    discarded = ([event for event in events if event["mapping_discarded"]]
                + [event for event in probe_events if event["mapping_discarded"]])
    tree_only_verified = [entry for entry in entries
                          if entry["verified_blob"]["size"] is not None
                          and not entry["verified_blob"]["evidence_recorded"]]
    try:
        source_file = str(Path(CONTRACT_FUNCTION.__code__.co_filename).relative_to(_ROOT))
    except (ValueError, TypeError, AttributeError):
        source_file = CONTRACT_FUNCTION.__code__.co_filename
    return {
        "contract": CONTRACT,
        "contract_qualname": CONTRACT_FUNCTION.__qualname__,
        "contract_source_file": source_file,
        "scope": "synthetic Git tree fixtures only; no GitHub, no network, no real file",
        "definitions": {
            "tree_hash_binding": TREE_HASH_BINDING,
            "examined_metadata": ("size value served in a Git tree entry; the tree hash "
                                  "does not bind it, so it is untrusted"),
            "verified_blob_size": ("size evidenced by a fetched blob object whose sha and "
                                   "decoded content length both match; never derived from "
                                   "a tree entry alone"),
            "discarded_mapping": ("cached tree mapping dropped by "
                                  "GitHubDocumentReader._discard_size_metadata after a "
                                  "size refusal, so a later request refetches metadata"),
        },
        "transport": {"kind": "in_memory_synthetic_git_data", "network": "NONE",
                      "calls": calls, "endpoints": sorted(endpoints)},
        "scenarios": scenario_reports,
        "contract_probes": probe_reports,
        "totals": {
            "scenarios": len(scenario_reports),
            "reads": sum(len(scenario["reads"]) for scenario in scenario_reports),
            "scenario_discard_events": len(events),
            "contract_probes": len(probe_reports),
            "contract_invocations": len(events) + len(probe_events),
            "mappings_actually_discarded": len(discarded),
            "entries_reported": len(entries),
            "entries_with_verified_blob_size": len(verified),
            "entries_tree_only_never_verified": len(entries) - len(verified),
        },
        "invariants": {
            "tree_hash_binds_size": False,
            "tree_only_size_became_verified": bool(tree_only_verified),
            "verified_size_without_blob_evidence": len(tree_only_verified),
            "network_calls": 0,
            "real_repository_calls": 0,
        },
    }


def main():
    report = build_report()
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 1 if report["invariants"]["tree_only_size_became_verified"] else 0


if __name__ == "__main__":
    sys.exit(main())
