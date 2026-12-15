# R09 — copy + pin local contrast, corrective receipt (2026-12-15)

**NO_CHANGE_REQUIRED / PARK_ARM_COPY_VARIANTS.** Actual executed local contrast, not runtime qualification. This receipt corrects an initial incomplete collision check: M01's earlier full report 795f6109ea104b11b4962ef0008bc12a9400a2ce (lines 58–75) already tested sendfile (64 MiB/5 pairs), error paths and independent inode, and explicitly parked syscall variants. This was rediscovered after the local R09 run. Do not count sendfile or the historical phase attribution as new work or independent qualification. Distinct delta only: copy_file_range comparator, combined copy+SHA readback timing at 16/128 MiB with/without DONTNEED hint, and fallback from actual partial calls on both kernel paths. No further copy investigation justified on this evidence. The decision agrees with M01; no product patch, no change to threshold or source integrity/admission.

Sources: original outer blob 5ed305c31e3f891fa372ced9650987a34b735f6b lines 115–122, exact historical log 876704a4fc8f733312dc3bd224f52d2f6146b3d4 both reread on main 35df420162fe4d9c6a5890a8f87c37f2ab6666d8. M01 already attributed 160.697729690 s copy phase (52.20882534% of 307.798018139 s outer) and 84.984 s HTTP. Our JS recalculation from exact monotonic markers agrees, not a new native measurement. Nominal payload 3,046,146,317 B / copy phase = 18.95575 MB/s, not device throughput (phase includes metadata/log flush). Owner storage release #7718773649; fresh M01 #7719208393; M02 #7719218074 still BLOCK_M02_DOUBLE_START_EXCLUSION. No launch, no source/permission/disk change.

Execution: local container Linux x86_64 overlay, Python 3.13.5, 4 GiB cgroup max observed, UID/GID of scratch process, not UID994. PID1843 python -B probe.py exit0: 57 functional checks, 27 measured randomized triplets (81 arm invocations), 6 warmup triplets not counted; synthetic non-sparse deterministic bytes, 16 MiB and 128 MiB only, same-source fresh O_EXCL destination, mode0400, fchown to own UID/GID, SHA-256 readback, distinct inode and link count; no complete outer or admission guard executed. Candidate uses kernel syscall on already-open FDs and preserves fallback from current offsets; OSError EIO/ENOSPC/EACCES/EPERM propagated. PID1869 python -B syscall_check.py exit0: 12 additional checks, genuine transfer 33,554,545 B by each syscall, exact observed offsets; genuine partial transfer then injected EXDEV with byte-exact fallback (1/8193/16777216 B); injected EIO/ENOSPC after genuine 4097 B transfer propagated with unchanged partial length. No actual UID994, no source immutability challenge on real host, no durability or filesystem allocation equivalence claim. DONTNEED is best effort, not verified cold cache.

| Profile | Baseline copy+pin ms | range ms | sendfile ms | range gain | sendfile gain |
|---|---:|---:|---:|---:|---:|
|16 MiB warm|13.599351|13.553144|13.354302|0.34%|1.80%|
|128 MiB warm|106.811063|104.944863|105.079511|1.75%|1.62%|
|128 MiB DONTNEED|120.721792|123.156264|115.827303|-2.02%|4.05%|

Frozen local screen >=5% median combined copy+pin gain in both large profiles and no >10% regression (not product criterion). Neither passes. Do not override M01's earlier threshold, actual ARM FS/cache/I/O/CPU UNKNOWN. Local no-change decision cannot refute benefit on actual host; no justified additional variants without fresh admitted workload evidence. No claim independent review of M01 or new product quality.

Archive proof.gz.b64 blob ef264962f46410abce05d2388051ce48bb737d6b, gzip SHA256 35139e2a150d8859667322ba12010665480a573294453dc8e47e38de982ea06e. Decode base64/gzip/JSON map of seven UTF-8 members into isolated scratch; preserve raw logs before running python -B probe.py then python -B syscall_check.py. baseline_excerpt.py is a manually transcribed/dedented excerpt of the pinned source (not rehash of full source). Archive exact local member SHA256:
baseline_excerpt.py ed78583ea499023067e99a5398164b447fcc2f21517e624a1986ec7717c4e2d0
probe.py 601952dc96edd583440e5078cecec1430bb0f06d2975182d55ee66b69f04c1b6
result.json a4f7eec973b5997364cc948b97a34e16f2c678381d7b147bedeb1130dbd8a465
run.log 8b71ed2149d9e7a28c267a17f6be96594ccd94a5331cc54a429dde8aa18579c4
syscall_check.py 45469a119709257183cfdb924420b75cd6dae76fa0a149656b02e4e3af5e7af3
syscall.log 4aaca4dc7b4af71977d0ebb9622eaecae29e3af23a581ecca924a142535eebd1
syscalls.json f2705e2295e54f30201e78dad13d0700647a5e971fcbe86bbe45c062886cd9d3

Next: reuse M01 timing parser and actual admitted mission only; leave M02 launch and M01 measurements with their owners. No independent new runtime task here, no replay of C2, no host/model/project access, no cost, no main/ETAT, no Work/Codex/automation.