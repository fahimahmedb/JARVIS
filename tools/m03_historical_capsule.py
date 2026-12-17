"""Seal the exact approved historical L06 projection, outside the queue.

This is never a user delivery, live service state, model test, or a Store
receipt. It reads only already-redacted pinned artifacts and can optionally
write one immutable capsule into a private directory selected by the operator.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from uuid import uuid4

PINS={
    "manual": {
        "ref": "ec2c11fc890ce5876ba882a8d6c22b2916c5426c",
        "path": "dev/m03/evidence/l06-manual-real-report.redacted.json",
        "blob": "45471e157de772de854c353d7e5f79d3dbeab1ad",
        "sha256": "3c674297091b1d0a199d62ca569b08d8e7bbad250638d3671812d0c5dfa4a920"
    },
    "brief": {
        "ref": "38d041687a6b246b66bc5a5186399c7be2a04f1a",
        "path": "dev/m04/evidence/l06-documentary-brief.json",
        "blob": "7372be6f8b653fec8f33273decc198a35fad4642",
        "sha256": "58797b12c31f315eccadbad438e8c259ca5e8618b72e70c612bbfb1d2596ca62"
    },
    "hermes": {
        "ref": "bbe7b046213b962421da1623158a2824899a0e85",
        "path": "dev/m04/evidence/native-documentary-review-l06.json",
        "blob": "d2396cdd288447b74323972e3163f02494815863",
        "sha256": "7315b2ab4c6941ffc97897c1c31fce84fca1e636d5a90bb16cf9c5a31213875f"
    },
    "webkit": {
        "ref": "64a42f639c5b5e696493206ac418f3d7073e0381",
        "path": "dev/m05/qa/m04_brief_publication_webkit_receipt.json",
        "blob": "ee36dae1856f323402d3e7b75bd5ee4f1cd747cb",
        "sha256": "d58573c61e181101adb54ce9e281a1fb124b09077514cb84f58bdac5b97e0e83"
    }
}
MAX=128*1024
HEX64=re.compile(r"[0-9a-f]{64}")
SCHEMA="JARVIS-M03-L06-HISTORY-CAPSULE/1"
SOURCE_COMMIT="f4c015a33d55eaba33e0dae5d721d2738740f29a"
REPORT="90a9f2b1723c04f68fb48cb9ba71476b0bcfa94d2919e430b11ff8e37808fe17"
PLAN="81b6542546b6537788abda0eed4bea2649184db25ea0e5428b5a41814cb413b5"
BRIEF_CANONICAL="551f5cccc8b771bd19a1d6645a89b50b37989294cb5c40dd96528daacc5e164d"


class Reject(ValueError):
    pass


def need(ok, code):
    if not ok:
        raise Reject(code)


def canonical(o):
    return json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_pairs(items):
    result={}
    for key,value in items:
        need(key not in result,"DUPLICATE_KEY")
        result[key]=value
    return result


def decode(raw):
    need(type(raw) is bytes and 0<len(raw)<=MAX,"INPUT_SIZE")
    return json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs)


def has_sha(value, field, expected=None):
    if type(value) is not dict:
        return False
    got=value.get(field)
    return (type(got) is str and bool(HEX64.fullmatch(got))
            and (expected is None or got==expected)
            and sha(canonical({k:v for k,v in value.items() if k!=field}))==got)


def read(path, *, dir_fd=None):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dir_fd)
    with os.fdopen(fd,"rb") as file:
        s=os.fstat(file.fileno())
        need(stat.S_ISREG(s.st_mode) and 0<s.st_size<=MAX,"NOT_BOUNDED_FILE")
        return file.read(MAX+1)


def pinned_local_objects(repo):
    """Use only the exact existing blobs; staged files or missing refs are never a fallback."""
    root=Path(repo).resolve(strict=True)
    env=dict(PATH=os.defpath, LANG="C", LC_ALL="C", GIT_CONFIG_NOSYSTEM="1",
             GIT_CONFIG_GLOBAL="/dev/null", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
             GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    prefix=["git","-c","protocol.allow=never","-C",str(root),"cat-file"]
    result={}
    for key,v in PINS.items():
        oid=v["blob"]
        check=subprocess.run(prefix+["-s",oid],env=env,capture_output=True,timeout=6,check=False)
        need(check.returncode==0 and check.stdout.strip().isdigit()
             and 0<int(check.stdout)<=MAX,"PINNED_GIT_OBJECT_MISSING_OR_OVERSIZED")
        blob=subprocess.run(prefix+["blob",oid],env=env,capture_output=True,timeout=6,check=False)
        raw=blob.stdout
        need(blob.returncode==0 and len(raw)==int(check.stdout)
             and hashlib.sha1(f"blob {len(raw)}".encode()+bytes((0,))+raw).hexdigest()==oid,
             "PINNED_GIT_OBJECT_MISMATCH")
        result[key]=raw
    return result


def flags():
    return dict(status="HISTORICAL_ONLY_NOT_A_TASK",evidence_kind="OFFLINE_HISTORICAL_REDACTED_PROJECTION",
                workflow_transition=None,authority_granted=False,automatic_readmission=False,
                current_status_established=False,current_stop_established=False,
                live_mission_finish="NOT_EXECUTED",live_queue_read=False,
                delivery_to_user_established=False,proof_of_new_model_call=False)


def build(*, manual, brief, hermes, webkit):
    wires=dict(manual=manual,brief=brief,hermes=hermes,webkit=webkit)
    for k,item in wires.items():
        need(type(item) is bytes and sha(item)==PINS[k]["sha256"],"PIN_"+k.upper())
    m,b,h,w=(decode(wires[k]) for k in ("manual","brief","hermes","webkit"))
    need(has_sha(m,"report_sha256",REPORT)
         and m["commit"]==SOURCE_COMMIT and m["plan_sha256"]==PLAN
         and m["mode"]=="HISTORICAL_CAPTURE_ONLY" and m["status"]=="LITERAL_FIELDS_RECOMPUTED"
         and m["authority_granted"] is m["mission_qualified"] is m["model_used"] is False
         and m["task_finish"]=="NOT_EXECUTED","MANUAL_SCOPE")
    need(b["schema"]=="JARVIS-M04-DOCUMENTARY-BRIEF/1" and b["portee"]=="RESTITUTION_HISTORIQUE"
         and b["nouvelle_lecture"] is b["fraicheur_etablie"] is False,"BRIEF_SCOPE")
    categories=[v["statut"] for v in b["reponses"]]
    need(categories==["COMPTAGE_HISTORIQUE","PREVU","TEST_ARCHIVE","NON_ETABLI","ACTUALITE_NON_VERIFIEE"],
         "BRIEF_QUESTIONS")
    n,c=m["counts"]["paths"],m["counts"]["references"]
    need(type(n) is type(c) is int and (n,c)==(7,18)
         and b["reponses"][0]["reponse"]==f"La lecture manuelle a relevé {n} documents et {c} références.",
         "BRIEF_COUNTS")
    need(h["scope"]=="M04_HISTORICAL_EDITORIAL_BRIEF_ACTUAL_AGENT_MOCK_PROVIDER"
         and h["real_model_calls"]==0 and h["original_dossier_used"] is h["oracle_used"] is h["production_service_used"] is False
         and canonical(h["nominal"]["publication"])==canonical(b)
         and h["nominal"]["lectures_preuves"]==1 and h["wrong_references"]["publication"] is None
         and h["wrong_references"]["preuves_permutees_refusees"] is True,"HERMES_WITNESS_SCOPE")
    need(w["source"]["commit"]==PINS["hermes"]["ref"] and w["source"]["git_blob"]==PINS["hermes"]["blob"]
         and w["source"]["sha256"]==PINS["hermes"]["sha256"]
         and w["checks"]["nominal_same_html_as_published_m04_l06"] is True
         and w["checks"]["wrong_references_publication_null"] is True
         and w["checks"]["displayed_answer_columns_left_when_null"]==0
         and w["checks"]["widths"]==[320,393,430] and w["checks"]["zooms"]==[100,200],"WEBKIT_WITNESS_SCOPE")
    body=dict(schema=SCHEMA, **flags(),
              historical_source=dict(commit=SOURCE_COMMIT,plan_sha256=PLAN,report_sha256=REPORT,
                                     documents=n,references=c),
              artifacts={k:{i:v[i] for i in ("ref","blob","sha256")} for k,v in PINS.items()},
              historical_checks=dict(hermes_mock_provider=True,real_qwen_tool_roundtrip=False,
                                     webkit_macos_before=True,ios_verified=False),
              public_brief=b)
    return dict(body,capsule_sha256=sha(canonical(body)))


def pinned_capsule(raw, expected):
    value=decode(raw)
    need(type(expected) is str and HEX64.fullmatch(expected) is not None
         and has_sha(value,"capsule_sha256",expected),"CAPSULE_PIN")
    need(value.keys()=={"schema","historical_source","artifacts","historical_checks",
                         "public_brief","capsule_sha256",*flags().keys()}
         and value["schema"]==SCHEMA and canonical({k:value[k] for k in flags()})==canonical(flags())
         and canonical(value["historical_source"])==canonical(dict(commit=SOURCE_COMMIT,plan_sha256=PLAN,
                                            report_sha256=REPORT,documents=7,references=18))
         and value["artifacts"]=={k:{i:v[i] for i in ("ref","blob","sha256")} for k,v in PINS.items()}
         and canonical(value["historical_checks"])==canonical(dict(hermes_mock_provider=True,
                             real_qwen_tool_roundtrip=False,webkit_macos_before=True,ios_verified=False))
         and sha(canonical(value["public_brief"]))==BRIEF_CANONICAL,
         "CAPSULE_SCOPE")
    return value


def publish(directory, packet):
    # A caller explicitly requests this local write; no network or overwrite.
    path=Path(directory)
    path.mkdir(mode=0o700,exist_ok=True)
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    temp=None
    try:
        info=os.fstat(fd)
        need(info.st_uid==os.getuid() and not info.st_mode&0o077,"PRIVATE_DIRECTORY_REQUIRED")
        raw=canonical(packet)+b"\n"
        pinned_capsule(raw,packet["capsule_sha256"])
        name="l06-history-"+packet["capsule_sha256"]+".json"
        temp=".l06-stage-"+uuid4().hex
        writer=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(writer,"wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        try:
            os.link(temp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
        except FileExistsError:
            need(read(name,dir_fd=fd)==raw,"EXISTING_FILE_DIFFERS")
        os.unlink(temp,dir_fd=fd)
        temp=None
        os.fsync(fd)
        return name
    finally:
        if temp is not None:
            try: os.unlink(temp,dir_fd=fd)
            except FileNotFoundError: pass
        os.close(fd)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    choices=p.add_subparsers(dest="step",required=True)
    pack=choices.add_parser("build")
    for field in PINS:
        pack.add_argument("--"+field,required=True)
    pack.add_argument("--publish-dir")
    git=choices.add_parser("build-from-git")
    git.add_argument("--git-repo",required=True)
    git.add_argument("--publish-dir")
    load=choices.add_parser("read")
    load.add_argument("--capsule",required=True)
    load.add_argument("--expected-capsule-sha256",required=True)
    load.add_argument("--brief-only",action="store_true",help="Return only the already verified historical brief")
    args=p.parse_args(argv)
    try:
        if args.step in {"build","build-from-git"}:
            values=pinned_local_objects(args.git_repo) if args.step=="build-from-git" else {
                k:read(getattr(args,k)) for k in PINS}
            result=build(**values)
            if args.publish_dir:
                publish(args.publish_dir,result)
        else:
            result=pinned_capsule(read(args.capsule),args.expected_capsule_sha256)
            if args.brief_only:
                result=result["public_brief"]
    except (Reject,ValueError,OSError,TypeError,KeyError,AttributeError,RecursionError,subprocess.SubprocessError):
        print('{"status":"HISTORY_WITHHELD","workflow_transition":null}',file=sys.stderr)
        return 2
    sys.stdout.buffer.write(canonical(result)+b"\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
