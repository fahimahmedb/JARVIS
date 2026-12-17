"""DEV process-budget probe of the extracted ordinary archive on the actual maximum input.

The limits applied here are per-process RLIMIT_AS and RLIMIT_CPU. This is not
a cgroup/systemd, Oracle ARM, cold-start service, or production performance test.
"""
from pathlib import Path
import argparse
import hashlib
import json
import resource
import subprocess
import sys
import tempfile
import time

from prove_hardened_ordinary_archive import CORE_PIN, blob, require, unpack, verified

MAX_BYTES = 1 << 20
ADDRESS_SPACE_BYTES = 128 << 20
CPU_SECONDS = 5

def limiter():
    resource.setrlimit(resource.RLIMIT_AS,(ADDRESS_SPACE_BYTES,ADDRESS_SPACE_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU,(CPU_SECONDS,CPU_SECONDS))

def run(root):
    builder=verified(root)
    with tempfile.TemporaryDirectory(prefix="m01-ordinary-budget-dev-") as name:
        d=Path(name)
        archive=d/builder.PACKAGE
        archive_sha=builder.build(archive)
        pkg=d/"payload"
        unpack(archive,pkg,d/"control")
        code=pkg/builder.DATA_NAME
        require(blob((code/"core.py").read_bytes())==CORE_PIN["gitBlob"],"extracted core differs")
        state=d/"state";state.mkdir(mode=0o700)
        timing={}
        def cli(label,*args,code_expected=0):
            start=time.monotonic()
            p=subprocess.run([sys.executable,"-IBS",str(code/"ordinary.py"),"--state",str(state),*args],
                             capture_output=True,text=True,timeout=20,preexec_fn=limiter)
            timing[label]=round(time.monotonic()-start,6)
            require(p.returncode==code_expected,"worker did not meet bounded probe: "+label)
            return json.loads(p.stdout)

        cli("initialize","init")
        require(cli("initial_fixture","wake")["status"]=="DONE_VERIFIED","missing baseline fixture")
        max_data=(b"x\n"*(MAX_BYTES//2))
        def put(name,data):
            file=state/"inputs"/name
            file.write_bytes(data);file.chmod(0o600)
            return hashlib.sha256(data).hexdigest()
        sha=put("maximum.bin",max_data)
        accepted=cli("maximum_submit","submit","line_count","maximum.bin",sha,str(MAX_BYTES//2))
        checked=cli("maximum_process","wake")
        proof=cli("maximum_receipt","receipt",accepted["task_id"])
        require(checked["task_id"]==accepted["task_id"] and checked["status"]=="DONE_VERIFIED"
                and proof["receipt"]["result"]==MAX_BYTES//2
                and proof["receipt"]["source_sha256"]==sha,"1 MiB check not verified")
        over=put("one_byte_over.bin",max_data+b"x")
        denied=cli("over_limit_refusal","submit","sha256","one_byte_over.bin",over,over,code_expected=2)
        require(denied["reason"]=="INPUT_SIZE_LIMIT" and cli("after_refusal","wake")["status"]=="IDLE",
                "oversized file reached the queue")
        return {"scope":"extracted ordinary archive, synthetic local x86_64 process only",
                "archive_sha256":archive_sha,"max_input_bytes":MAX_BYTES,"line_count":MAX_BYTES//2,
                "limit_plus_one_refused_before_queue":True,"observed_wall_seconds":timing,
                "rlimit_cpu_seconds":CPU_SECONDS,"rlimit_address_space_bytes":ADDRESS_SPACE_BYTES,
                "wall_timeout_per_call_seconds":20,"systemd_or_cgroup_exercised":False,
                "oracle":False,"model_or_network":False,"install":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-assembly",required=True,type=Path)
    opt=p.parse_args()
    print(json.dumps(run(opt.private_assembly.absolute()),sort_keys=True))
