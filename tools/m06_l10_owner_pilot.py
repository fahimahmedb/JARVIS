#!/usr/bin/env python3
"""Offline OWNER pilot for contextual receipt inspection, synthetic fixtures only.

Run from a trusted checkout: python3 -I -B tools/m06_l10_owner_pilot.py
No real repository argument, network, model, active skill, or authorization.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NATIVE = "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/"
PINS = {
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "d2082b3e6d81836a878d6eea5275d28a628ce542",
    "tools/recovered_skill_guards.py": "33bf7ffaeac5e7147f5584022d64919c3bed4c21",
    "deploy/hermes/upstream-reference/MANIFEST.json": "f74b68036915ae1d359068860e4eebada03d9fe6",
    NATIVE+"sources.py": "e824ef56bb7b4092e82c80af9cac0c957abd2caf",
    NATIVE+"_hermes_home.py": "072f4680c4fdf8059ca68c7930f303023ee92411",
    "tools/m06_l10_receipt_dev.py": "457b1c8c70240cc6608a1c1221e63dd31f8b8165",
    "tools/m06_l10_receipt_dev_test.py": "f3546c85b30745335437e66680527a358c74a89d",
}


def preflight():
    if not __debug__ or sys.version_info < (3, 11) or os.name != "posix" or not sys.flags.isolated:
        raise ValueError("Python 3.11+ POSIX, -I and no optimization required")
    for rel, expected in PINS.items():
        p=ROOT/rel
        if not p.is_file() or p.is_symlink() or p.resolve()!=p.absolute():
            raise ValueError("NONCANONICAL_COMPONENT "+rel)
        raw=p.read_bytes()
        actual=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        if actual!=expected:
            raise ValueError("COMPONENT_DRIFT "+rel)
    sys.path[:0]=[str(ROOT),str(ROOT/NATIVE)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family",choices=("maintenance","training"),default="maintenance")
    parser.add_argument("--case",choices=("current","stale","cross-project","negation"),default="current")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--quote",help="Optional exact quotation from the synthetic receipt")
    mode.add_argument("--search",help="Literal search through current granted synthetic receipt (M04)")
    args=parser.parse_args()
    try:
        preflight()
        from jarvis.core import Refusal
        from jarvis.memory import DocumentGrant, document_matches
        from tools.recovered_skill_guards import Refusal as QuoteRefusal
        from tools.m06_l10_receipt_dev import inspect_receipt
        from tools.m06_l10_receipt_dev_test import FAMILIES, PATH, fixture, commit
        _,positive,negative=next(row for row in FAMILIES if row[0]==args.family)
        with tempfile.TemporaryDirectory(prefix="m06-owner-receipt-") as tmp:
            root=Path(tmp).resolve()
            repo,memory,oldgrant=fixture(root,"a","DEV: "+positive+"\n")
            _,_,other=fixture(root,"b","OTHER: "+positive+"\n")
            c,b=commit(repo,"DECISION: "+negative+"\nNOTE: not "+positive+"\n")
            grant=DocumentGrant("a",c,((PATH,b),))
            if args.case=="stale":
                grant=oldgrant
            elif args.case=="cross-project":
                grant=other
            query=args.quote if args.quote is not None else (negative if args.case=="current" else positive)
            try:
                if args.search is not None:
                    doc=memory.read_document(grant,PATH)
                    hits=document_matches(doc,args.search)
                    memory.assert_current(doc)
                    result={**hits,"scope":"BOUND_TEXT_ONLY","project":doc.project,
                        "commit":doc.commit,"path":doc.path,"blob":doc.blob,
                        "text_sha256":doc.sha256,"claim_status":"UNKNOWN","authority_granted":False}
                else:
                    result=inspect_receipt(memory,grant,PATH,query)
            except (Refusal,QuoteRefusal) as exc:
                print(json.dumps({"pilot":"synthetic-only","family":args.family,"case":args.case,
                    "result":"REFUSED","reason":str(exc),"authority_granted":False},ensure_ascii=False))
                return 2
            no_match=args.search is not None and result["matching_lines"]==0
            print(json.dumps({"pilot":"synthetic-only","family":args.family,"case":args.case,
                "result":"NO_MATCH" if no_match else "BOUND_TEXT_ONLY",**result},ensure_ascii=False,indent=2))
            return 3 if no_match else 0
    except (OSError,ValueError,RuntimeError) as exc:
        print("PILOT_BLOCK:",str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
