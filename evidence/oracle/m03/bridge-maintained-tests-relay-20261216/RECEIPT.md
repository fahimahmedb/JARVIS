# M03 — maintained bridge tests, isolated DEV relay — 2026-12-16

Status: PASS_SCOPE_M03_LEASE_SCOPE_MAINTAINED_8_OF_8 + PASS_SCOPE_M03_BRIDGE_MAINTAINED_AFTER_TEST_API_FIX_3_OF_3. Original candidate maintained bridge test: FAIL (2/3, one ERROR). PARK_CYCLE_INTEGRATION; no promotion.

## Exact subject
Parent bridge 5265c8c3e520ba7b9d5639aeebe05503b97afee4; main observed ac0f098d81e931ec647296857dd318aac7a87965. Source pins verified using git hash-object on the Mac private scratch:
- jarvis/__init__.py 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51
- jarvis/core.py 8d94f837c7c40f39e9478fda6715012883c5c6fe
- jarvis/supervisor.py 1abc6f00e0433c47b7ce999c20a2a374989b14cb
- jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56
- jarvis/model.py 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4
- tests/test_core.py fccd5edd90bbccb9e13f99ae159a18be4faf4953
- tests/test_supervisor.py 5ee95fe0075f900a2ac626f638e7cb4040e69608 (original), a441c45383de05fb3deb4f878bd7734161906476 (corrected).
7/7 exact original blobs. No full checkout claimed. Python 3.13.7; Mac scratch mode 0700, isolated HOME/TMPDIR and Git config. Real SQLite/GitMemory on local synthetic fixtures; deterministic backend only.

## Executed and challenge
python3 -S -B -m unittest discover -s tests -p test_core.py -k scope_for_lease -v: 8/8, exit 0.
python3 -S -B -m unittest discover -s tests -p test_supervisor.py -k claim_document_scope -v: original 2/3, exit 1. AttributeError: Store has no resume method, line 194. The existing API is stop(project, value=False); only the synthetic test invocation changed. No product source changed and no actual STOP resumed.
After exactly that substitution, same supervisor selector: 3/3, exit 0. Core 8/8 reused, not repeated. The corrected test proves stale callback remains false after fixture STOP/RESUME. This is not a native runtime or OS STOP proof.

## Primary logs
- bridge-original.log: Git blob 6c7d752243da979001c3185693b0fb3d7becc5bc; SHA-256 48ef01cc5d435dc2b32f462bf49f302d744b0b0cd604ce16c1b36d0197d44ea3
- bridge-corrected.log: Git blob af8b3100802ae0b01789015f8841da57970bb16a; SHA-256 7988c7b96c85d74dc8163b40267ea2b70d3552a23fe1a7be436561f61427f3c2

## Limits and next step
Only 11 targeted maintained methods (8 core, 3 supervisor), not entire package or runtime. No native M04 binder, document mission, model, Oracle, Quant, credentials, real project, service, network calls to model or real STOP; no permission or resource changes. Old thread activity UNKNOWN; distinct scratch and candidate branch, no shared production state. PR99 OPEN/DRAFT and its T8 provenance finding unchanged; do not adopt it silently. M04 accepted preexisting single-lease tuple; next reconcile overlaps and wire the existing lease into the actual cycle without a second claim, then qualify separately. C2 STOP/NON_EXECUTED and other existing gates remain unchanged.
