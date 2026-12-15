"""Offline release check on a clean research checkout. No network or model."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
SCRIPTS={
    "cost_turn":"d01-cost", "cost_loss":"loss-cost", "registry_trial":"registry",
    "cost_allocation":"allocation", "cost_team":"team", "cost_direction":"direction",
    "learn_trial":"learning", "recall_trial":"recall", "discovery_trial":"discovery",
    "falsify_more":"refutations", "chronology_trial":"chronology",
}
DYNAMIC={"python","arch","sqlite","median_wall_cpu_ns","wall_cpu_ns","median_ns","samples_ns",
         "wall_ns","cpu_ns","median_wall_ns","total_ns","first_read_wall_ns",
         "python_peak_bytes","peak_bytes","faster_than_00","faster_than_general",
         "faster_than_certificate","summary"}


def stable(data):
    if type(data) is dict:
        return {k:stable(v) for k,v in data.items() if k not in DYNAMIC}
    if type(data) is list:
        return list(map(stable,data))
    return data


def verify_files(root):
    count=0
    for line in (root/"SHA256SUMS").read_text().splitlines():
        expected,name=line.split("  ",1)
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:
            raise RuntimeError(f"manifest drift: {name}")
        count+=1
    print(root.name,"hashes",count,flush=True)


def run(script, *args):
    return subprocess.check_output([sys.executable,"-I","-B",script+".py",*args],cwd=HERE)


def main():
    if not (sys.flags.isolated and sys.dont_write_bytecode and __debug__):
        raise SystemExit("use python3 -I -B reproduce.py")
    print("HEAD",subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE,text=True).strip())
    verify_files(HERE.parent/"phase2")
    verify_files(HERE)
    print(run("check").decode().strip(),flush=True)
    diff=hashlib.sha256(run("opportunity")).hexdigest()
    if diff!="ab4a30dbb487b89b520bdc62fe2908466d40041f3f40eb7134a3e8f5fa6d1489":
        raise RuntimeError("opportunity patch drift")
    print("M03 diff",diff,flush=True)
    for script,stem in SCRIPTS.items():
        expected=json.loads((HERE/"evidence"/(stem+".json")).read_bytes())
        actual=json.loads(run(script))
        if script=="registry_trial":
            # The temporary installation path is part of the tool envelope.
            for record in (expected,actual):
                full,stub=record.pop("sizes")
                if not full>stub>0:
                    raise RuntimeError("unexpected envelope")
        if stable(actual)!=stable(expected):
            raise RuntimeError(f"stable fields differ: {script}")
        print(stem,"stable fields OK",flush=True)
    print("timings, platform, allocation peaks and speed comparisons excluded",flush=True)


if __name__=="__main__":
    main()
