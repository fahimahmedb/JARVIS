# R09 — ROOTLOSS compatibility solver — DEV only
Claim #7735167688; independent from #7733866897 (not replayed). Consumer source R08 #7734987952, commit 029008cffe04d328deddaa0e2c3547e7d3789a95. Base main 03549909144c30fbf7551e6e5c5078b7496fa24f.
 
Decision: PASS_LOCAL_CANDIDATE / PARK_ADOPTION. No integration, promotion, runtime or permission change. Candidate replaces recursive set-union search with sorted-family compatibility masks, preserving first lexicographic witness; callback count/order, input validations, limits unchanged.
 
Source pins pre/post: root_loss.py 391286476bdd0734bde5d858ec67bc2005d2f08b; team.part 92dc437d382e02aaa49f6432d224ebdc920e6118; evidence.part f69ed0e52eb2e83efac8e9129be25c50ef8db44a; strategy.part aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4. Candidate team.part 32c476e97dc8cdcf968018dc8c597d0c2899de5c, other 3 unchanged.
 
Actual isolated Chat Linux x86_64 Python 3.13.5 PID591 exit0; PID absent after exit. 100/100 full parity + callback sequences, 9/9 guards, 566 residual results verified against independent exhaustive combinations/cardinality oracle. Explicit fragment assembly (not native full package import). 32 timing pairs and 16 tracemalloc peak pairs, AB/BA; GC enabled. Frozen gate: at least one max profile paired median gain >=20% AND >=0.5ms; no paired regression >20% AND >0.5ms or peak regression >20% AND >8192 bytes. Gate true.
 
| Profile | Median A ms | Median B ms | Paired median gain % | Paired gain ms | Peak A/B bytes |
|---|---:|---:|---:|---:|---:|
|4x8|0.173892|0.194752|-8.4447|-0.014506|13384/13888|
|8x16|0.412241|0.457567|-10.5087|-0.042769|29128/25896|
|14x64 pairs|3.302492|3.053817|7.8183|0.256357|126760/122644|
|14x64 bridges|6.382102|3.712124|40.2105|2.491931|122768/117908|
 
Bridge profile paired range +24.97% to +67.78%, 36 critical roots. Small profile overhead is real; no universal speedup; 1/2 max profiles meet gain threshold; no threshold regression. Peaks are Python traced allocations, not RSS. Synthetic data, not actual evidence admission, ARM, mission or end-to-end.
 
Archive exact GET blob a43cf7009cfe413b82295f59bdd83addba238230 at 997aafa8a105268d1bb39c0b83910d348a44aa59; 7409 ASCII bytes incl LF; decoded gzip 5555B SHA256 2bc34b5906285edaf4c70023d5e2a863a590676047e610863e8149b464b5b597. Local decode equality verified. Members bench.py 182d254ac86298fe9bead36c93089986b3d7ea4a, candidate.patch fc9d21dd356857d99d7cc7a9351b9f63cf36816e, raw.json 59a9ef1358cf1a77c0ff4b48979c2dedd18a970d, terminal.log b37ea8b890efa8dae0c427b3142e32dd8807c795. Hashes are Git blobs. Reproduce in new isolated scratch only: decode base64/gzip JSON into named files; materialize four pinned R08 source files into original/, copy into candidate/, apply candidate.patch in candidate/ (patch -p1), run python -I -B bench.py. No external dependencies. 
Next: independent consumer review against exact patch, keep PARK until relevant measured workload and authorized integration. Do not replay old R09 lot, STOP or blocked operations. No Oracle/Mac/Quant/production access. No activation.
