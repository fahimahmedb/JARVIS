#!/usr/bin/env python3
"""PR5 synthetic lineage witness; no semantic duplicate detector."""
from collections import defaultdict
from hashlib import sha256
from itertools import combinations, product
import json
import platform

SPLITS = ("dev", "calibration", "final")
VALID = ("NO_KNOWN_CROSSING_IN_ATTESTED_FIXTURE",)


def content(label):
    return sha256(label.encode("ascii")).hexdigest()


def row(node, split=None, family="shared-domain", body=None):
    return {"node": node, "split": split, "family": family, "sha": content(body or node)}


def manifest_control(rows):
    # This intentionally ignores ancestry. Three digests can be different even
    # when the observations descend from the same assigned task or fixture.
    groups = {split: [r["node"] for r in rows if r["split"] == split] for split in SPLITS}
    hashes = [content(json.dumps(sorted(group), separators=(",", ":"))) for group in groups.values()]
    nodes = [r["node"] for r in rows if r["split"] in SPLITS]
    return all(groups.values()) and len(set(hashes)) == 3 and len(set(nodes)) == len(nodes)


def components(nodes, edges):
    root = {n: n for n in nodes}

    def find(n):
        while root[n] != n:
            root[n] = root[root[n]]
            n = root[n]
        return n

    for a, b in edges:
        fa, fb = find(a), find(b)
        if fa != fb:
            root[fa] = fb
    clusters = defaultdict(set)
    for n, split in nodes.items():
        if split is not None:
            clusters[find(n)].add(split)
    crossings = sum(len(labels) > 1 for labels in clusters.values())
    counts = tuple(sum(s in labels for labels in clusters.values()) for s in SPLITS)
    return crossings, counts


def lineage(rows, edges, topology_attested):
    if topology_attested is not True:
        return ("UNKNOWN_NO_PROVENANCE_ATTESTATION",)
    incomplete = False
    nodes, valid_rows, seen = {}, [], set()
    for r in rows:
        if (type(r) is not dict or set(r) != {"node", "split", "family", "sha"}
                or type(r["node"]) is not str or not r["node"]
                or r["split"] not in (*SPLITS, None) or type(r["family"]) is not str
                or type(r["sha"]) is not str or len(r["sha"]) != 64
                or any(c not in "0123456789abcdef" for c in r["sha"])):
            incomplete = True
            continue
        if r["node"] in seen:
            incomplete = True
        seen.add(r["node"])
        valid_rows.append(r)
    # A duplicate identity is not eligible even to witness a positive link.
    counts = defaultdict(int)
    for r in valid_rows:
        counts[r["node"]] += 1
    identical = defaultdict(list)
    for r in valid_rows:
        if counts[r["node"]] == 1:
            nodes[r["node"]] = r["split"]
            identical[r["sha"]].append(r["node"])
    normalized = []
    for edge in edges:
        if (type(edge) is not tuple or len(edge) != 2 or any(
                type(n) is not str or n not in nodes for n in edge)):
            incomplete = True
            continue
        normalized.append(edge)
    for group in identical.values():
        normalized += [(group[0], n) for n in group[1:]]
    crossing, units = components(nodes, normalized)
    if crossing:
        return ("BLOCK_KNOWN_CROSS_SPLIT_LINEAGE", crossing, incomplete)
    if incomplete or not all(units):
        return ("UNKNOWN_INCOMPLETE_LINEAGE",)
    return (*VALID, units)


def reference(nodes, edges):
    # Independent pairwise reachability rather than merging components.
    adjacent = defaultdict(set)
    for x, y in edges:
        adjacent[x].add(y)
        adjacent[y].add(x)

    def connected(x, y):
        visited, pending = {x}, [x]
        while pending:
            n = pending.pop()
            if n == y:
                return True
            for z in adjacent[n] - visited:
                pending.append(z)
                visited.add(z)
        return False

    cross = any(
        nodes[a] is not None and nodes[b] is not None and nodes[a] != nodes[b] and connected(a, b)
        for a,b in combinations(nodes, 2)
    )
    units = []
    for split in SPLITS:
        described = []
        for n in nodes:
            if nodes[n] == split and all(not connected(n, r) for r in described):
                described.append(n)
        units.append(len(described))
    return cross, tuple(units)


def test():
    clean = [row("d", "dev"), row("c", "calibration"), row("f", "final")]
    lineage_nodes = clean + [row("bridge"), row("ancestor")]
    good = (*VALID, (1, 1, 1))
    crossing = ("BLOCK_KNOWN_CROSS_SPLIT_LINEAGE", 1, False)
    unknown = ("UNKNOWN_INCOMPLETE_LINEAGE",)
    cases = [
        ("nominal_same_broad_family", clean, [], True, good),
        ("reverse_row_order", list(reversed(clean)), [], True, good),
        ("two_unlinked_dev_distinct_clusters", clean + [row("d2", "dev")], [], True,
         (*VALID, (2,1,1))),
        ("two_linked_dev_same_cluster", clean + [row("d2", "dev")], [("d","d2")], True, good),
        ("direct_final_lineage", clean, [("d","f")], True, crossing),
        ("reversed_edge_direction", clean, [("f","d")], True, crossing),
        ("shared_unassigned_ancestor", lineage_nodes, [("d","ancestor"),("f","ancestor")], True,
         crossing),
        ("transitive_unassigned_bridge", lineage_nodes,
         [("d","ancestor"),("ancestor","bridge"),("bridge","f")], True, crossing),
        ("dev_calibration_crossing", clean, [("d","c")], True, crossing),
        ("calibration_final_crossing", clean, [("c","f")], True, crossing),
        ("same_bytes_distinct_ids", [row("d","dev",body="identical"), row("c","calibration"),
         row("f","final",body="identical")], [], True, crossing),
        ("unknown_ancestor", clean, [("d","missing")], True, unknown),
        ("malformed_edge", clean, [("d",[])], True, unknown),
        ("identity_duplicated", clean + [row("d","final")], [], True, unknown),
        ("known_crossing_with_incomplete_inventory", clean, [("d","f"),("d","missing")], True,
         ("BLOCK_KNOWN_CROSS_SPLIT_LINEAGE", 1, True)),
        ("content_hash_wrong_type", [*clean[:2], {**clean[-1], "sha": 99}], [], True, unknown),
        ("absent_independent_attestation", clean, [("d","f")], False,
         ("UNKNOWN_NO_PROVENANCE_ATTESTATION",)),
        ("truthy_attestation_not_boolean", clean, [], "yes", ("UNKNOWN_NO_PROVENANCE_ATTESTATION",)),
        ("missing_final_partition", clean[:2], [], True, unknown),
    ]
    for name, rows, links, attested, expected in cases:
        got = lineage(rows, links, attested)
        assert got == expected, (name, got, expected)
        print(name, "MANIFEST_SHAPE", manifest_control(rows), got)
    assert all(manifest_control(c[1]) for c in (cases[4], cases[6], cases[7], cases[8], cases[9], cases[10]))
    ids = ("a", "b", "c", "d")
    links = tuple(combinations(ids, 2))
    n = both = 0
    for flags in product((False,True), repeat=len(links)):
        all_edges = [edge for flag, edge in zip(flags,links) if flag]
        for labeling in product((*SPLITS,None), repeat=len(ids)):
            nodes = dict(zip(ids,labeling))
            roots, counts = components(nodes, all_edges)
            crossed, ref = reference(nodes, all_edges)
            assert (bool(roots), counts) == (crossed, ref), (all_edges,nodes)
            n += 1
            both += crossed
    assert (len(cases), n) == (19, 16384)
    print(f"FIXED_CASES={len(cases)} ALL_SMALL_GRAPHS={n} CROSSING_DETECTED={both} DISAGREEMENTS=0")
    print("PASS_SCOPE_DOCUMENTED_LINEAGE_FIXTURE_ONLY")


if __name__ == "__main__":
    print("PYTHON", platform.python_version(), platform.system(), platform.machine())
    test()
