#!/usr/bin/env python3
"""Synthetic CLI acceptance, isolated subprocesses, keys never printed."""
import hashlib
import json
from pathlib import Path
import os
import secrets
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
PILOT=HERE/'m06_f24_retained_pilot.py'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def run(args,key,code,marker):
    p=subprocess.run([sys.executable,'-I','-B',str(PILOT),*args],input=key,capture_output=True,timeout=40)
    out=p.stdout.decode()+p.stderr.decode()
    assert p.returncode==code and marker in out,(p.returncode,code,out)
    if key: assert key.rstrip(b'\n') not in p.stdout+p.stderr
    return p.stdout.decode()

def main():
    key=secrets.token_urlsafe(32).encode()
    with tempfile.TemporaryDirectory(prefix='m06-retained-test-',dir=HERE.parent) as temp:
        parent=Path(temp).resolve()
        p=run(['create','--output-parent',str(parent),'--key-stdin'],key,0,'PILOT_CREATED_SYNTHETIC_ONLY')
        data=dict(line.split('=',1) for line in p.splitlines() if '=' in line)
        folder=Path(data['ARCHIVE_DIRECTORY']); digest=data['RECEIPT_SHA256']
        assert folder.parent==parent and set(x.name for x in folder.iterdir())=={'backup.gpg','receipt.json'}
        assert sha(folder/'receipt.json')==digest and sha(folder/'backup.gpg')==data['ARCHIVE_SHA256']
        assert folder.stat().st_mode&0o777==0o700 and all(p.stat().st_mode&0o777==0o600 for p in folder.iterdir())
        print('RETAINED_CASE create_separate_process PASS',flush=True)
        base=['recover','--directory',str(folder),'--receipt-sha256',digest,'--key-stdin']
        original={p.name:p.read_bytes() for p in folder.iterdir()}
        def unchanged(): assert {p.name:p.read_bytes() for p in folder.iterdir()}==original
        run(base,key,0,'PILOT_RECOVERY_VERIFIED_SYNTHETIC_ONLY'); unchanged()
        print('RETAINED_CASE fresh_recover PASS',flush=True)
        run(base,secrets.token_urlsafe(32).encode(),2,'DECRYPTION_REFUSED');unchanged()
        print('RETAINED_CASE wrong_key PASS',flush=True)
        run(base,b'',2,'KEY_MISSING_OR_MALFORMED');unchanged()
        print('RETAINED_CASE missing_key PASS',flush=True)
        wrong=base.copy();wrong[wrong.index(digest)]='0'*64
        run(wrong,key,2,'INDEPENDENT_RECEIPT_MISMATCH');unchanged()
        print('RETAINED_CASE wrong_independent_receipt PASS',flush=True)
        arc=folder/'backup.gpg';raw=original[arc.name];arc.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        run(base,key,2,'ARCHIVE_DIGEST_MISMATCH')
        receipt=folder/'receipt.json';meta=json.loads(original[receipt.name]);meta['archive_sha256']=sha(arc);receipt.write_text(json.dumps(meta))
        run(base,key,2,'INDEPENDENT_RECEIPT_MISMATCH')
        assert sha(receipt)!=digest
        arc.write_bytes(raw);receipt.write_bytes(original[receipt.name]);unchanged()
        print('RETAINED_CASE archive_tamper_and_rehashed_receipt PASS',flush=True)
        alias=parent/'jarvis-f24-pilot-alias';alias.symlink_to(folder,target_is_directory=True)
        bad=base.copy();bad[bad.index(str(folder))]=str(alias)
        run(bad,key,2,'NONCANONICAL_DIRECTORY');alias.unlink();unchanged()
        print('RETAINED_CASE alias_refused PASS',flush=True)
        os.chmod(arc,0o644);run(base,key,2,'UNSAFE_ARCHIVE_FILE');os.chmod(arc,0o600);unchanged()
        print('RETAINED_CASE public_mode_refused PASS',flush=True)
        marker=folder/'unrelated';marker.write_text('fixture');run(base,key,2,'UNEXPECTED_ARCHIVE_CONTENTS');marker.unlink();unchanged()
        print('RETAINED_CASE unexpected_file_refused PASS',flush=True)
        p2=run(['create','--output-parent',str(parent),'--key-stdin'],key,0,'PILOT_CREATED_SYNTHETIC_ONLY')
        folder2=Path(dict(line.split('=',1) for line in p2.splitlines() if '=' in line)['ARCHIVE_DIRECTORY'])
        assert folder2!=folder;unchanged()
        print('RETAINED_CASE second_create_no_overwrite PASS',flush=True)
        run(base[:-1],b'',2,'KEY_REQUIRES_TTY_OR_EXPLICIT_PIPE')
        print('RETAINED_CASE implicit_pipe_refused PASS',flush=True)
        assert len(list(parent.iterdir()))==2
    print('PASS_F24_RETAINED_OWNER_CLI=11/11',flush=True)
    print('OWN_TEST_ARCHIVES_CLEANED',not parent.exists(),flush=True)

if __name__=='__main__':main()
