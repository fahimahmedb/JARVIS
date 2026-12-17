"""M01: compare archived inputs in two local, read-only snapshots, never run them.
Usage: python3 -IB verify.py DIR_MAIN DIR_CANDIDATE
DIR_MAIN is JARVIS f4c015a33d55eaba33e0dae5d721d2738740f29a.
DIR_CANDIDATE is JARVIS 5085635075ecb0c2f53b0cb1ac62af0753a0c067.
The frozen Git object IDs below bind every byte consumed.
"""
import ast
import hashlib
import json
import sys
from pathlib import Path

INPUTS = {
  "diag": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py",
    "5ac5c052b4982c2f493de18fe190c0ef501ee2f1"
  ],
  "acct": [
    "evidence/oracle/reuse/COORD_HERMES_VERIFY_L09A_CHAIN_20261212.md",
    "83bc21aafb6c97a03e960848c97f95a60faae427"
  ],
  "metadata": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/metadata-denial-outer.log",
    "163847bba4178342658638c1403b6f7bc02713bc"
  ],
  "orig": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py",
    "71d3825b73fb918b298e1b407f1843d7d27dcca5"
  ],
  "oldCode": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/metadata-denial-dev.py",
    "7d940074489bb662f9fc3408b075531f2c240f3d"
  ],
  "qa": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/exclusive-qa-offline-outer.log",
    "9f66d4e43f83b4fdb97a61f57ec59ca3254f4a3a"
  ],
  "qa1": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/exclusive-qa-init-outer.log",
    "615fc15d60011d8501319a88f0575666357356d4"
  ],
  "cold": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/native-exclusive-arm-cold-outer.log",
    "876704a4fc8f733312dc3bd224f52d2f6146b3d4"
  ],
  "frozen": [
    "evidence/oracle/reuse/m02-dedicated-model-20261213/exclusive-qa-offline-m02-proof.events.jsonl",
    "39afccf0add50f150ef257b82df06c661b0536f8"
  ],
  "PM_OFFLINE_QUALIFICATION": [
    "evidence/oracle/reuse/COORD_M02_PM_OFFLINE_QUALIFICATION_20261213.md",
    "39ae2c1e633c0a538c28512085437c364131ce62"
  ],
  "APP_OFFLINE_QUALIFICATION": [
    "evidence/oracle/reuse/COORD_M02_APP_OFFLINE_QUALIFICATION_20261213.md",
    "5f0796958568a5674b41f7c31b00987d53b070f8"
  ],
  "HERMES_NATIVE_WITNESS": [
    "evidence/oracle/reuse/COORD_M02_HERMES_NATIVE_WITNESS_20261213.md",
    "d8b1b448f5d4e0571b772cb7bc8b2bf1b6f7dcbb"
  ],
  "last": [
    "evidence/m01/oracle-online-readonly-reconciliation-20261216-160120Z/RECEIPT.md",
    "803ad85463434558f3497f6a5b59548ec927f623"
  ]
}

def need(ok, what):
    if not ok:
        raise ValueError(what)

def only(it):
    item, = it
    return item

def witness(key, raw):
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    need(blob == INPUTS[key][1], "blob mismatch: " + key)
    src = raw.decode("utf-8")
    lines = src.splitlines()
    out = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}

    def contains(*items):
        for item in items:
            need(item in lines, key + ": " + item)

    if key in {"diag", "orig", "oldCode"}:
        # Never import or execute the archived runner, not even its preflight.
        tree = ast.parse(src)
        home = only(n.value.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "home" for t in n.targets))
        loop = only(n for n in ast.walk(tree) if isinstance(n, ast.For) and
                    ast.unparse(n.target) == "(srcpath, dest)")
        pairs = []
        for pair in loop.iter.elts:
            left, right = pair.elts
            need(isinstance(left, ast.BinOp) and isinstance(left.op, ast.Add)
                 and isinstance(left.left, ast.Name) and left.left.id == "home", "bind source")
            pairs.append(home + ast.literal_eval(left.right) + ":" + ast.literal_eval(right))
        need(len(pairs) == len(set(pairs)) == 4, "four distinct pairs")
        out["binds"] = sorted(pairs)
        out["lines"] = len(lines)
        out["fixed"] = [hashlib.sha256(line.encode()).hexdigest() for line in lines]
        need("PASS_HERMES_ISOLATED_SOURCE_BOOTSTRAP" not in src, "unexpected bootstrap dependency")
        need("sources=[]  # no inference weights or runtime" in src, "no-model inputs")
        inner = ast.literal_eval(only(n.value for n in tree.body if isinstance(n, ast.Assign)
                          and any(isinstance(t, ast.Name) and t.id == "DEV_SCRIPT" for t in n.targets)))
        checks = [n for n in ast.walk(ast.parse(inner))
                  if isinstance(n, ast.For) and ast.unparse(n.target) == "(rel, expected)"]
        out["pins"] = dict(ast.literal_eval(only(checks).iter))
        need(len(out["pins"]) == 8, "eight source pins")
        need("9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571" in inner,
             "Python binary pin")
        if key == "diag":
            contains("RESERVE_BYTES=18000000*1024+2*1024**3", "PAYLOAD_BYTES=0",
                     "EXPANDED_BYTES=250*1024**2", "LOG_BYTES=2*128*1024**2",
                     '    need(available()>=7*1024**2,"HOST_MEMORY_ADMISSION")',
                     '    needed=RESERVE_BYTES+PAYLOAD_BYTES+EXPANDED_BYTES+(LOG_BYTES if same else 0)',
                     '        need(free_bytes(evidence_parent)>=RESERVE_BYTES+LOG_BYTES,"EVIDENCE_DISK_RESERVE")')
    elif key == "acct":
        contains("PASS_SCOPE_DEDICATED_SOURCE_VERIFIED", "PASS_POST_BOOTSTRAP_CHECK", "VERIFY_EXIT=0")
    elif key == "frozen":
        need([json.loads(x)["reason"] for x in lines] ==
             ["HTTP_METHOD"] * 4 + ["PRIOR_CAPTURE_FAILURE"] * 3, "QA events")
    elif key == "last":
        need("11223048" in src and "40609112064" in src and
             "UNKNOWN_GLOBAL_QUIESCENCE" in src, "limited read-only snapshot")
    else:
        props = ast.literal_eval(only(line.removeprefix("ENVELOPE_PROPERTIES ") for line in lines
                                      if line.startswith("ENVELOPE_PROPERTIES ")))
        need((props["User"], props["Group"]) == ("994", "987"), "witness identity")
        contains("PASS_IDENTITY_NO_PRIVILEGES 994 987", "PASS_READONLY_MOUNTS", "PASS_OWN_TRANSIENT_CLEANUP",
                 "UNIT_AFTER LoadState=not-found", "ActiveState=inactive", "SubState=dead")
        out["mounts"] = props["BindReadOnlyPaths"].split()
        if key == "PM_OFFLINE_QUALIFICATION":
            contains("SUBPROCESS 0 Python 3.14.9", "SUBPROCESS 0 uv 0.13.5 (aarch64-unknown-linux-gnu)",
                     "PASS_SCOPE_M02_NATIVE_TOOL_STORE", "PASS_SCOPE_M02_PM_MANAGER_OFFLINE_EXACT_FOUR",
                     "M02_PM_QUAL_EXIT 0")
            out["dest"] = only(s.split()[1] for s in lines if s.startswith("PM_PRIVATE_DESTINATION "))
        elif key == "APP_OFFLINE_QUALIFICATION":
            contains("PASS_REUSED_STORE_EXACT_TREE_DIGESTS", "PASS_REUSED_APP_EXACT_76", "M02_APP_WITNESS_EXIT 0")
        elif key == "HERMES_NATIVE_WITNESS":
            contains("PASS_REUSED_APP_IDENTITY_NO_REINSTALL", "PASS_HERMES_NATIVE_CLI_HELP",
                     "PASS_SCOPE_M02_HERMES_NATIVE_CONFIG_PATH_OFFLINE", "M02_HERMES_NATIVE_EXIT 0")
        else:
            contains("PASS_DEV_HERMES_SOURCE_AND_PYTHON_PINS", "Finished with result: success")
            out["route"] = int(only(s.split()[1] for s in lines if s.startswith("M02_MODEL_ROUTE_EXIT ")))
            if key == "cold":
                contains("PASS_DEV_HERMES_QWEN_NATIVE_TOOL_LOOP_ONLY")
    return out

def join(data):
    need(set(data) == set(INPUTS), "missing input")
    current = data["diag"]
    binds = current["binds"]
    for k in ("oldCode", "orig"):
        prev = data[k]
        need(prev["binds"] == binds and prev["pins"] == current["pins"], "unexpected input drift")
        changed = [i for i,(a,b) in enumerate(zip(prev["fixed"], current["fixed"], strict=True),1)
                   if a != b]
        need(changed == [11,193], "outer envelope drift")
    pm = data["PM_OFFLINE_QUALIFICATION"]["dest"]
    for key in ("store","manager"):
        need(pm + "/" + key + ":/scratch/" + key in binds, "native PM store")
    rows = ("APP_OFFLINE_QUALIFICATION", "HERMES_NATIVE_WITNESS", "cold", "qa1", "qa", "metadata")
    for k in rows:
        present = data[k]["mounts"]
        for pair in binds:
            # Do not silently accept a second mapping to the same target.
            target = pair.split(":")[1]
            need([x for x in present if x.split(":")[1] == target] == [pair], k + ": " + target)
    for k, expected in (("cold",0),("qa1",55),("qa",55),("metadata",0)):
        need(data[k]["route"] == expected, "consumer exit mismatch")
    reserve = 18_000_000 * 1024 + 2 * 1024**3
    expand, log = 250 * 1024**2, 2 * 128 * 1024**2
    return {"git_blobs":len(data), "pairs_per_witness":len(binds), "witnesses":len(rows),
        "matching_mount_pairs":len(binds)*len(rows), "PM_destination_to_store_manager":True,
        "outer_changed_lines_only":[11,193], "source_pins_unchanged":len(current["pins"]),
        "qa_success_banner_but_route_55":2, "candidate_sha256":current["sha256"],
        "same_FS_bytes":reserve+expand+log, "split_home_bytes":reserve+expand,
        "split_evidence_bytes":reserve+log, "start_mem_available_KiB":7*1024**2,
        "scope":"HISTORICAL_INPUTS_ONLY_NOT_HOST_ADMISSION"}

def adversarial(data):
    from copy import deepcopy
    counts={}
    def reject(name, fn, match):
        try:
            fn()
        except ValueError as exc:
            need(match in str(exc), "unexpected error " + str(exc))
            counts[name] = counts.get(name,0) + 1
            return
        raise AssertionError(name)
    for k in ("APP_OFFLINE_QUALIFICATION","HERMES_NATIVE_WITNESS","cold","qa1","qa","metadata"):
        for pair in data["diag"]["binds"]:
            src,dest = pair.split(":")
            alt=src+"-other:"+dest
            for op in ("omit","duplicate","swap_source"):
                variant=deepcopy(data)
                mounts=variant[k]["mounts"]
                if op!="duplicate": mounts.remove(pair)
                if op!="omit": mounts.append(alt)
                reject(op,lambda:join(variant), k + ": " + dest)
    for k in ("qa1","qa"):
        variant=deepcopy(data)
        variant[k]["route"]=0
        reject("green_banner_not_consumer_success",lambda:join(variant),"consumer exit mismatch")
    for k in ("oldCode","orig"):
        variant=deepcopy(data)
        variant[k]["fixed"][143]="wrong"
        reject("outer_drift",lambda:join(variant),"outer envelope drift")
    variant=deepcopy(data)
    variant["PM_OFFLINE_QUALIFICATION"]["dest"]+=".other"
    reject("PM_wrong_destination",lambda:join(variant),"native PM store")
    for k in INPUTS:
        reject("unbound_bytes",lambda:witness(k,b"changed"),"blob mismatch")
    print(json.dumps({"negative_cases":sum(counts.values()),"rejected_as_expected":counts},sort_keys=True))

if __name__ == "__main__":
    main_dir,candidate_dir = map(Path,sys.argv[1:])
    records = {k:witness(k, ((candidate_dir if k=="diag" else main_dir) / name).read_bytes())
               for k,(name,_) in INPUTS.items()}
    print(json.dumps(join(records),sort_keys=True))
    adversarial(records)
