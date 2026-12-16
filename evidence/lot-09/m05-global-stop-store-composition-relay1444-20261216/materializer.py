import tempfile,pathlib,runpy,hashlib
with tempfile.TemporaryDirectory(prefix="m05-global-stop-materialized-") as root:
 p=pathlib.Path(root);(p/"jarvis").mkdir()
 for name,src in FILES.items():(p/"jarvis"/name).write_bytes(src.encode())
 w=p/"witness.py";w.write_bytes(WITNESS.encode())
 print("WITNESS",hashlib.sha1(b"blob "+str(len(WITNESS.encode())).encode()+b"\0"+WITNESS.encode()).hexdigest(),flush=True)
 runpy.run_path(str(w),init_globals={"PINS":PINS})
assert not pathlib.Path(root).exists()
print("MATERIALIZED_SCRATCH_CLEANED",flush=True)
