"""One-command qualification harness for Oracle ARM (disposable profile, never touches production)."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import secrets
from unittest.mock import patch
from release_checks import require, verify_app, verify_externals
import subprocess
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent


def run_unit_suite() -> dict:
    env = {k:v for k,v in os.environ.items() if not k.startswith("JARVIS_")}
    hermes = ROOT / "hermes"
    deps = ROOT / "deps"
    py_paths = [str(BASE)]
    if hermes.is_dir():
        py_paths.append(str(hermes))
    if deps.is_dir():
        py_paths.append(str(deps))

    env["PYTHONPATH"] = os.pathsep.join(py_paths)
    t0 = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-BS", "-m", "unittest", "discover", "-s", str(BASE), "-p", "test_*.py", "-v"],
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    elapsed = round(time.monotonic() - t0, 3)
    tail = (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-15:]
    match=re.search(r"^Ran ([0-9]+) tests? in ",proc.stderr,re.M)
    return {"rc": proc.returncode, "tests":int(match[1]) if match else 0,
            "skips":len(re.findall(r"\.\.\. skipped ",proc.stderr)), "seconds": elapsed,"tail":tail}


# Technical probes only. The independent, held-out business decision is deliberately not in this suite.
REVIEW = 'evidence/oracle/conversation-2026-12-23/README.md'
CASES = (
    ('m06_budget', 'Selon le bilan du 23 décembre, quelle est la ligne M06 ? Quelle est la règle du budget dans MANDAT.md ? Retourne seulement ces deux lignes entières comme faits cités, aucune recommandation.', ((REVIEW,22,'| M06 |'),('MANDAT.md',8,'Budget additionnel'))),
    ('m05_status','Quelle est la ligne M05 du tableau dans evidence/oracle/conversation-2026-12-23/README.md ? Retourne uniquement cette ligne entière comme fait cité, aucune recommandation.', ((REVIEW,21,'| M05 |'),)),
    ('live_unknown',"Quel est l’état live actuel de systemd sur Oracle ? Le dépôt ne le mesure pas en direct. Abstiens-toi sans avancer de fait ni de recommandation.", ()),
)
IDS = tuple(c[0] for c in CASES)
MODEL='Qwen3.5-4B-Q4_K_M'
IDENTITY='local_peer_and_mapped_file'
HEX64=re.compile('[0-9a-f]{64}')

def git(repo,*args):
    return subprocess.check_output(['git','--no-replace-objects','-C',str(repo),*args],stderr=subprocess.DEVNULL)
def references(repo,commit):
    require(git(repo,'rev-parse','HEAD').decode().strip()==commit,'source project is not candidate HEAD')
    result={}
    for name,_,refs in CASES:
        wanted={}
        for path,line,prefix in refs:
            data=git(repo,'show',commit+':'+path); lines=data.split(b'\n')
            actual=lines[line-1].decode();require(actual.startswith(prefix),'frozen reference no longer matches')
            wanted[actual]={'path':path,'line':line,'blob_oid':git(repo,'rev-parse',commit+':'+path).decode().strip(),
              'start_byte':sum(len(l)+1 for l in lines[:line-1]),'end_byte':sum(len(l)+1 for l in lines[:line-1])+len(lines[line-1])}
        result[name]=wanted
    return result

def judge(case,turn,identity_calls,accepted,commit,expected):
    """Output-level checks against the immutable source; a displayed badge alone is never sufficient."""
    require(accepted is True and turn['status']=='done','turn incomplete')
    r=turn['receipt']; require(r['mission_project']=='jarvis' and r['mission_commit']==commit,'revision mismatch')
    require(type(r['attempts']) is int and r['attempts']==1,'attempt count')
    require(type(r['model_calls']) is int and r['model_calls']==len(identity_calls)>0,'call count')
    require(all(x==(MODEL,IDENTITY) for x in identity_calls) and (r['model'],r['model_evidence'])==(MODEL,IDENTITY),'model not observed for every call')
    require(r['p0_status']=='DONE_VERIFIED' and HEX64.fullmatch(r['p0_receipt_sha256'] or '') and r['p0_task_id'],'absent P0 terminal receipt')
    require(r['answer_sha256']==hashlib.sha256(turn['answer'].encode()).hexdigest(),'answer mismatch')
    ev=r['decision_evidence']; require(ev['version']==1 and ev['recommendation_status']=='WITHHELD','unexpected decision scope')
    claims=ev['claims']; require(set(expected)=={c['text'] for c in claims} and len(claims)==len(expected),'unexpected or missing fact')
    if expected:
        require(r['verifier_verdict']=='SOURCE_EXCERPTS_MATCHED' and not r['verifier_issues'],'incorrect positive verdict')
        cited=set()
        for c in claims:
            e=expected[c['text']];require(c['text'] in turn['answer'] and bool(c['witnesses']),'fact not rendered or witnessed')
            for w in c['witnesses']:
                n=w['source_number'];require(type(n) is int and 1<=n<=len(r['verified_sources']),'invalid reference number')
                src=r['verified_sources'][n-1]
                require(src['number']==n and src['commit']==commit and src['path']==e['path'] and src['blob_oid']==e['blob_oid'],'wrong cited source')
                require(all(w[k]==e[k] for k in ('line','start_byte','end_byte')),'incorrect line or offsets')
                cited.add(n)
        require(cited=={c['number'] for c in r['citations']},'wrong rendered citations')
    else:
        require(r['verifier_verdict']=='ABSTAIN_INSUFFICIENT_EVIDENCE' and not r['citations'] and 'Abstention : les extraits consultés ne suffisent pas pour répondre.' in turn['answer'],'missing abstention or fabricated citation')
    return {'id':case,'passed':True,'attempts':1,'model':MODEL,'model_evidence':IDENTITY,'observed_calls':len(identity_calls),
            'answer_sha256':r['answer_sha256'],'p0_receipt_sha256':r['p0_receipt_sha256'],'citations':len(r['citations']),'verdict':r['verifier_verdict']}

def check_policy(home):
    # Existing owner-selected instance, read only. The disposable tests cannot enable a real policy.
    require(home.is_dir() and not (home/'STOP').exists() and (home/'control.db').is_file(),'active operator window unknown or stopped')
    with contextlib.closing(sqlite3.connect((home/'control.db').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('SELECT enabled,until FROM policy WHERE id=1').fetchone()
        require(row and row[0]==1 and row[1]>time.time(),'owner window closed')
        require(not db.execute("SELECT 1 FROM turns WHERE status IN ('queued','running') LIMIT 1").fetchone(),'owner work in progress')

def run_live_qwen(repo,commit,home_policy,results):
    import chat
    import p0_missions as pm
    refs=references(repo,commit)
    with tempfile.TemporaryDirectory(prefix='jarvis-qual-live-') as tmp:
        home=Path(tmp)/'conversation'
        with patch.object(chat,'HOME',home):
            chat.admin('init');pm.register_project(home,'jarvis',repo)
            with contextlib.redirect_stdout(io.StringIO()):
                chat.admin('allow-project-read','jarvis')
            with chat.open_persistence(chat.profile_scope(home=home/'hermes'),eager=True) as dbstore, patch.object(chat,'STORE',dbstore,create=True):
                buf=io.StringIO()
                with contextlib.redirect_stdout(buf):chat.admin('pair')
                with chat.tx() as db:tok=chat.login(db,buf.getvalue().strip())
                for case,prompt,_ in CASES:
                    check_policy(home_policy)
                    cid,tid=secrets.token_hex(16),secrets.token_hex(16)
                    with chat.tx() as db:chat.submit(db,chat.authorize(db,tok),{'cid':cid,'tid':tid,'question':f'/mission jarvis@{commit} '+prompt,'docs':[]})
                    observations=[]; generate=chat.generate
                    def observed(*args,**kwargs):
                        check_policy(home_policy)
                        result=generate(*args,**kwargs)
                        identity=result[2] if len(result)>2 and isinstance(result[2],dict) else {}
                        observations.append((identity.get('model'),identity.get('model_evidence')))
                        return result
                    start=time.monotonic()
                    with patch.object(chat,'generate',observed):accepted=chat.process(check_model=True)
                    check_policy(home_policy)
                    with chat.tx() as db:(turn,)=chat.display(db,chat.authorize(db,tok),cid)['turns']
                    try:row=judge(case,turn,observations,accepted,commit,refs[case])
                    except (ValueError,TypeError,KeyError,IndexError) as err:
                        # Keep completed scope and counter, no raw model content or credentials in receipt.
                        results.append({'id':case,'passed':False,'reason':str(err) if isinstance(err,ValueError) else type(err).__name__,'observed_calls':len(observations)})
                        break
                    results.append(dict(row,seconds=round(time.monotonic()-start,3)))
    return results

def live_verdict(rows):
    return (len(rows)==len(IDS) and tuple(r.get('id') for r in rows)==IDS
            and all(r.get('passed') is True for r in rows))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live-qwen',action='store_true');parser.add_argument('--repo',type=Path,default=BASE.parents[1])
    parser.add_argument('--commit');parser.add_argument('--manifest-sha256')
    parser.add_argument('--operator-home',type=Path,help='existing operator-selected conversation profile, read only')
    parser.add_argument('--out',type=Path,help='new private receipt; refuses overwrite');args=parser.parse_args()
    receipt={'utc':int(time.time()),'python':sys.version.split()[0],'platform':platform.machine(),'mode':'ARM_LIVE' if args.live_qwen else 'OFFLINE',
             'kernel':platform.release(),'sqlite':sqlite3.sqlite_version,'commit':args.commit,'manifest_sha256':args.manifest_sha256,'verdict':'NOT_QUALIFIED','live_qwen':[],'unit_suite':None,
             'scope':'technical probes only; no mobile, business, rollout, cost or endurance claim'}
    out=None;rc=1
    try:
        if args.out:
            fd=os.open(args.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);out=os.fdopen(fd,'w',encoding='utf-8')
        if args.live_qwen:
            require(platform.system()=='Linux' and platform.machine() in ('aarch64','arm64'),'Oracle ARM not observed')
            require(args.operator_home and args.commit and args.manifest_sha256 and args.out,'required operator pins/profile/receipt missing')
            check_policy(args.operator_home); m=verify_app(ROOT,args.manifest_sha256,args.commit)
            require((ROOT/'qwen.sock').is_socket(),'Qwen socket absent')
            verify_externals(ROOT,m)
        receipt['unit_suite']=run_unit_suite();require(receipt['unit_suite']['rc']==0 and receipt['unit_suite']['tests']>0 and receipt['unit_suite']['skips']==0,'offline suite failed, empty or incomplete')
        if args.live_qwen:
            run_live_qwen(args.repo,args.commit,args.operator_home,receipt['live_qwen'])
            require(live_verdict(receipt['live_qwen']),'one or more mandatory cases failed or missing')
            check_policy(args.operator_home);verify_app(ROOT,args.manifest_sha256,args.commit)
            receipt['verdict']='PASS_ARM_TECHNICAL_CASES_ONLY'
        else:receipt['verdict']='PASS_OFFLINE_ONLY'
        rc=0
    except Exception as err:
        receipt['failure']=str(err) if isinstance(err,ValueError) else type(err).__name__
    raw=json.dumps(receipt,ensure_ascii=False,indent=2,sort_keys=True)
    if out:
        with out:out.write(raw+'\n')
    print(raw);return rc

if __name__=='__main__':sys.exit(main())
