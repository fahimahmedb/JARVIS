"""Extract twice-built artifact and exercise the exact, independent fixture worker."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build_document_rehearsal as b


def check(condition):
    if not condition:
        raise AssertionError("extraction contract mismatch")


def main():
    ref,pins,worker,scenario=map(lambda s:Path(s).resolve(),sys.argv[1:])
    pins_data=json.loads(pins.read_text())
    with tempfile.TemporaryDirectory(prefix="document-deb-check-") as directory:
        root=Path(directory)
        dirs=[root/"one",root/"two"]
        for d in dirs:
            d.mkdir()
        one,two=[b.build(ref,pins,worker,d) for d in dirs]
        payload=one.read_bytes()
        check(payload==two.read_bytes())
        meta=root/"metadata"
        subprocess.run(["/usr/bin/dpkg-deb","-e",str(one),str(meta)],check=True,timeout=10)
        check({p.name for p in meta.iterdir()}=={"control"})
        extracted=root/"pkg"
        subprocess.run(["/usr/bin/dpkg-deb","-x",str(one),str(extracted)],check=True,timeout=10)
        app=extracted/b.APP_REL
        examples=extracted/b.EXAMPLES
        expected={b.APP_REL+"/"+k for k in pins_data["files"] if not k.startswith("tests/")}
        expected.update({b.APP_REL+"/fixture_worker.py",b.EXAMPLES+"/jarvis-doc-dev.service",
                         b.EXAMPLES+"/jarvis-doc-dev.timer"})
        check({str(p.relative_to(extracted)) for p in extracted.rglob("*") if p.is_file()}==expected)
        systemd_exit=b.verify_units(examples/"jarvis-doc-dev.service",examples/"jarvis-doc-dev.timer")
        exercised=subprocess.run([sys.executable,"-IBS",str(scenario),str(ref),str(pins),str(app)],
                                  check=True,capture_output=True,timeout=30)
        verdict=json.loads(exercised.stdout)
        check(verdict["using_extracted_archive"] and verdict["worker_sha256"]==b.ENTRY_SHA)
        systemd=subprocess.check_output(["/usr/bin/systemd-analyze","--version"],text=True,timeout=5).splitlines()[0]
        result={"schema":"JARVIS-M01-DOCUMENT-DEB-EXTRACTION/1","candidate":b.CANDIDATE,"archive":one.name,
                "archive_sha256":hashlib.sha256(payload).hexdigest(),"archive_bytes":len(payload),
                "package_byte_reproducible":True,"archive_control_files":["control"],
                "source_paths_exact":len(expected),"unit_example_verify_exit":systemd_exit,"systemd_parser":systemd,
                "python":sys.version.split()[0],"live_systemd":False,"archive_installed":False,
                "host_contacted":False,"model_started":False,"route_created":False,
                "worker_test":verdict}
    check(not root.exists())
    print(json.dumps({**result,"temporary_archive_and_state_removed":True},sort_keys=True,indent=2))


if __name__=="__main__":
    main()
