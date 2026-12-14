# R09 — FIND_MANY request-local performance candidate (DEV only)
14 Dec 2026. Consumer M04/M06; not a promotion or independent review.
Base 29f7710d4752f3cd7a3d9fc5927bde3b921fa438. M01 PR66 partial resource archive and PR72 admission guard retained; M04 PR74/75 retained. Astra II paired cost method consulted. PR76 513264e87ec815c5aadf8390c52c40a3ebd9eda2 changes the checker, not these producer hunks; composition not yet tested.
 
## Decision
Reuse the LF split within a single validated find_many request, retain sequential query guards and final guard; ASCII byte length equals character count, non-ASCII uses existing UTF-8 encoding. No persistent cache, no permission change, no transport, model or Oracle execution. Single find remains supported. Full mission gain UNKNOWN.
 
## Primary evidence
Python 3.13.5 Linux x86_64; actual pinned source excerpts, with fixture reader and unused import facades, real page validation and document_result. Baseline full blobs memory 74fe8113f3512d58450d3342d33ed8cdaebd8d56, bridge 09840d87ebce6ae7e8c70d9ace38b5295a768e92; candidate full blobs memory 2af130fb20f88543ffd53e7df66128ba785f4d39, bridge 8a4c29b6771328f2ba283f96ce0bb61436ec5a38. Source excerpt SHA1 plain 0184d212296d78b3f2a8a79d3cdefa28eeae6fc4 / e4a66f29462284256098961c74911802653816c5; candidate 917d5bfa4256bb76c88c23777b81453f3dfa5e09 / 954c80d443103fb5f9869ec64381d49ccfd5aeaf.
PID757 exit 0: 776 independent per-request oracle comparisons in both arms; 191 guard/refusal scenarios trace parity; cross-grant scope check. PID777 exit 0: 11 profiles, 12 counterbalanced paired rounds each (132 pairs), CPU and wall, equality checked. PID801/825/836 exit 0: separate peak Python allocations, not RSS. Acceptance threshold: reject median slowdown >10% AND >0.10ms; reject peak growth >10% AND >128 KiB. All final profiles meet these criteria. No claim of statistical significance or production safety.
 
| Profile | Baseline median ms | Candidate median ms | Peak A bytes | Peak B bytes |
|---|---:|---:|---:|---:|
| ascii_dense4 |24.426|20.362|3209324|3209324|
| utf8_mixed4 |23.911|19.675|8450165|8441825|
| sparse4 |17.354|14.348|3209036|3209036|
| tiny_lines4 |291.984|262.182|5794301|5791697|
| lf_only4 |530.967|449.502|9560321|9559313|
| long_line4 |7.424|5.584|3209261|3209261|
| long_utf84 |8.006|7.616|3209255|3209255|
| ascii_single |9.751|10.183|3209324|3209324|
| utf8_single |10.844|11.768|8441689|8441633|
| dense_single |117.597|116.228|5791537|5791481|
| small4 |0.040|0.028|5619|5771|
 
Rejected variants: regex dense ASCII 34.783 -> 46.538 ms (partial timed-out run); byte preparation long ASCII heap 3209261 -> 4243430; byte-offset variant long UTF8 8.816 -> 13.095 ms. Final D avoids these regressions under stated thresholds; single-query slowdown and noisy small fixture retained, not concealed. Warm local component timings, no end-to-end mission, no Oracle, no actual transport, no model, no change to main or consumer branches.
 
## Reproduce from Git objects
Archives are base64(gzip(JSON mapping file name to contents)).
runner.json.gz.b64 blob 0437152b26e3b4c799dc6235ab01721f319f1ca4, gzip SHA256 edee824c6c8338684041a89a032719b990fa009a3b03403e3a0aa012477ee91a.
measurements.json.gz.b64 blob 28369080bb6a27ae256b3127cb91128829d8ee7d, gzip SHA256 bf54eb3038ab364bf3a3a6bf21730fc5476e3ce36fd480dd8cd6355a7a1adf67. Contains final primary logs and every paired wall/CPU round plus rejected excerpts.
Run in fresh scratch, with repo available locally, never execute in production. Set REPO to absolute path of repo, CAND to exact support commit containing this receipt; extract source using git show and verify pins (runner asserts them). Example:
 
```python
import base64,gzip,json,os,pathlib,subprocess
repo=os.environ['REPO']; cand=os.environ['CAND']
def show(ref,path):
    return subprocess.check_output(['git','-C',repo,'show',ref+':'+path])
for name,body in json.loads(gzip.decompress(base64.b64decode(show(cand,'evidence/r09/find-many-perf-dev-20261214/runner.json.gz.b64')))).items():
    pathlib.Path(name).write_text(body)
for ref,mname,bname in [('29f7710d4752f3cd7a3d9fc5927bde3b921fa438','memory-prefix.py','bridge-excerpt.py'),(cand,'memory-candidate.py','bridge-candidate.py')]:
    m=show(ref,'jarvis/memory.py').decode()
    b=show(ref,'jarvis/hermes_document.py').decode()
    pathlib.Path(mname).write_text(m[:m.index('\n\n@dataclass(frozen=True)\nclass SourceTask')])
    pathlib.Path(bname).write_text(b[b.index('def _request'):b.index('\n\ndef _checked_projection')])
```
 
```sh
python -I -B runner.py qualify
python -I -B runner.py time
python -I -B runner.py memory ascii_dense4 utf8_mixed4 sparse4 long_line4 long_utf84 ascii_single utf8_single small4
python -I -B runner.py memory tiny_lines4 dense_single
python -I -B runner.py memory lf_only4
```
 
Next: M04/M06 review exact diff; preserve PR76 cross-query checks; qualify composition and native mission when admitted, not merge from R09. No operational authority asserted.
