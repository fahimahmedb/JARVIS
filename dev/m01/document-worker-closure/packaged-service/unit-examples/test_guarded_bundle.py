"""Build the inert, reproducible pilot bundle; verify its gate from actual extraction."""
from io import BytesIO
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
UNITS=("jarvis-advice-user-fixture.service","jarvis-advice-user-fixture.timer")
WAKES={"1fe5bfb2565cbfcf324809ba4a162f9e3ed77a5b":"0.0.4","4fc85ec6bdaa56ccd9e6b9eabc1775c88bdc7090":"0.0.5"}


def need(ok,why="BUNDLE_INTEGRITY"):
    if not ok:
        raise AssertionError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def emit(path,files):
    with tarfile.open(path,"x:",format=tarfile.USTAR_FORMAT) as pack:
        for name,raw in sorted(files.items()):
            item=tarfile.TarInfo(name)
            item.size=len(raw); item.mode=0o644; item.uid=item.gid=0; item.mtime=1797505200
            pack.addfile(item,BytesIO(raw))


def harness(script):
    s=importlib.util.spec_from_file_location("m01_guarded_packaging_harness",script)
    m=importlib.util.module_from_spec(s)
    sys.modules[s.name]=m
    s.loader.exec_module(m)
    return m


def test(argv):
    need(os.geteuid()>0 and sys.flags.isolated)
    os.umask(0o077)
    source,pins,worker,gate,harness_file=map(lambda s:Path(s).resolve(strict=True),argv)
    h=harness(harness_file)
    raw_pins=json.loads(pins.read_text())
    version=WAKES.get(raw_pins["wake_commit"])
    need(version is not None and h.NAME==f"jarvis-document-wake-fixture_{version}-1_all.deb")
    name=f"jarvis-guarded-fixture-{version}-bundle.tar"
    needed={k:v for k,v in raw_pins["files"].items() if k not in h.OVERLAY}
    units={p:(HERE/p).read_bytes() for p in UNITS}
    gate_bytes=gate.read_bytes()
    need(b"fixture_runtime_gate.py" in units[UNITS[0]] and all(b"[Install]" not in u for u in units.values()))
    with tempfile.TemporaryDirectory(prefix="m01-pilot-bundle-") as directory:
        root=Path(directory)
        inner=root/h.NAME
        h.pkg(source,needed,worker.read_bytes(),inner)
        archive=inner.read_bytes()
        files={f"archive/{h.NAME}":archive,"overlay/fixture_runtime_gate.py":gate_bytes,
               **{f"examples/{name}":payload for name,payload in units.items()}}
        checksums={name:sha(data) for name,data in files.items()}
        files["SHA256SUMS"]="".join(f"{h}  {name}\n" for name,h in sorted(checksums.items())).encode()
        files["SCOPE.json"]=(json.dumps({"schema":"JARVIS-M01-GUARDED-EXTRACT-BUNDLE/1",
            "worker":raw_pins["wake_commit"],"admission":"none; synthetic inline fixture only",
            "install":False,"service_activated":False,"model_or_network":False},sort_keys=True)+"\n").encode()
        one=root/name;two=root/"second.tar"
        emit(one,files);emit(two,files)
        payload=one.read_bytes()
        need(payload==two.read_bytes(),"NONREPRODUCIBLE_BUNDLE")
        expanded=root/"outer";expanded.mkdir()
        with tarfile.open(one,"r:") as pack:
            need(set(pack.getnames())==files.keys())
            for item in pack:
                need(item.isfile() and item.name in files and item.size==len(files[item.name]))
                raw=pack.extractfile(item).read()
                need(raw==files[item.name],"OUTER_BYTES_CHANGED")
                p=expanded/item.name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(raw)
        stage=root/"unpacked"
        subprocess.run(["/usr/bin/dpkg-deb","-x",expanded/"archive"/h.NAME,stage],check=True)
        app=stage/h.DIR
        need({str(p.relative_to(app)) for p in app.rglob("*") if p.is_file()}==set(needed)|{"service_fixture.py"})
        (app/"fixture_runtime_gate.py").write_bytes((expanded/"overlay/fixture_runtime_gate.py").read_bytes())
        need(sha((app/"fixture_runtime_gate.py").read_bytes())==checksums["overlay/fixture_runtime_gate.py"])
        no_queue=root/"queue-must-not-be-opened"
        gate_run=subprocess.run(["/usr/bin/setsid","--fork","--wait","/usr/bin/python3","-IBS",
            app/"fixture_runtime_gate.py",no_queue,"0"*64],capture_output=True,check=False,timeout=10,
            stdin=subprocess.DEVNULL)
        observation=json.loads(gate_run.stdout)
        need(gate_run.returncode==2 and observation["status"]=="BLOCK_BEFORE_OPENING_QUEUE" and not no_queue.exists())
        analysis=subprocess.run(["/usr/bin/systemd-analyze","verify","--man=no",
            *(expanded/"examples"/p for p in UNITS)],capture_output=True,text=True,timeout=10)
        need(analysis.returncode==0 and not analysis.stderr.strip(),analysis.stderr)
        receipt={"schema":"JARVIS-M01-GUARDED-EXTRACT-BUNDLE-TEST/1","bundle_sha256":sha(payload),
            "bundle_bytes":len(payload),"archive_sha256":sha(archive),"outer_path_pins":checksums,
            "sealed_builds_exactly_equal":True,"worker_pin":raw_pins["wake_commit"],
            "cloud_staged_gate_outcome":observation,"cloud_queue_opened":False,
            "unit_verify_exit":analysis.returncode,"installed":False,"oracle_contacted":False,
            "started_systemd_unit":False,"state_or_route_created":False}
    need(not root.exists(),"SCRATCH_REMAINS")
    print(json.dumps({**receipt,"scratch_removed":True},sort_keys=True,indent=2))


if __name__=="__main__":
    test(sys.argv[1:])
