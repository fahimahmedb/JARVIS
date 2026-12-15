# R09 — quote receipt snapshot cost, 15/12/2026

**NO_CHANGE_REQUIRED / PARK_RETAIN / REJECT_REJOIN_FIXTURE_ONLY.** M06 consumer. New work after R09 terminal #7718738954, unrelated to PR81 pagination and current R07/M04 composition. Base main 35df420162fe4d9c6a5890a8f87c37f2ab6666d8. No product file touched. Old R09 lot terminal found; physical chat state UNKNOWN. No concurrent lot on this path observed.

## Sources and executed scope

- tools/m06_l10_receipt_dev.py full blob c6dad37397d7aa2853b3b05822baff6bb5d619f8, Git SHA recomputed locally.
- tools/recovered_skill_guards.py full remote blob 33bf7ffaeac5e7147f5584022d64919c3bed4c21; locally executed SourceEvidence and verify_bound_quote exact excerpt, 1376 bytes FNV32 85a4d66c.
- deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py full remote blob e824ef56bb7b4092e82c80af9cac0c957abd2caf; local lines 232–264 exact excerpt 1531 UTF8 bytes FNV32 3ccb5106. Upstream pin Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Actual native matching and all bound quote checks executed; manifest/module loader and trusted-memory read/current replaced with explicit fixture facades. No runtime, Git acquisition, full M06 coverage, Oracle, model or mission claimed.
- Baseline encodes joined segment text then decodes original raw snapshot after guard. Retain variant f5e362602d6c5bda7bc810c6d6388a5a9f6869fb reuses joined text throughout guard; rejoin variant 9eb9f112edd4025ff736bd27c70b95a63cd22473 rejoins after guard. No removal of citation/hash/authority checks.
- Exact executed harness [benchmark.py](benchmark.py) blob 01564f4c338df4691c22ae0681eef328255b49f5, SHA256 3f947db608332f066df06f7b61bbd9f4eee1f75d0279b17310b8853db2a87329. Python 3.13.5 Linux x86_64 PID415, exit0. [Raw result](raw-result.json.gz.b64) blob 7df66fdc3598786231da59d337fac3de2a66a1a7, gzip SHA256 33dc8198def8648fc0ca629d35e92d4426866e908c21a4124067c8396230ba95, decompressed JSON SHA256 3ed0d407c0ed8d880b12e767a9bc27b22df207ccd84ce06d67a58fb50a9257eb. Both blobs match local Git hashes on readback.

## Test and result

142 functional cases (21 accepted, 121 refused/errored by the baseline), equal result or exception and read/current trace on both variants. Nominal, ambiguity/overlap, Markdown, normalization-only, UTF8, CRLF, boundary, digest and revocation. Extra injected mutation after real guard: baseline/retain preserve original snapshot, both OK with final current; rejoin ERR before final current. This is a deliberately mutated fixture, not evidence that native frozen PinnedDocument can actually be modified through the guard. Reject rejoin as unnecessary semantic weakening; no exploit claim. Exact substring shortcut is not equivalent to upstream normalizer (three markup words normalize to empty).

144 triplets (12 orders, 2 cycles of all six permutations per profile; 432 timed executions), 12 profiles, 3 separate tracemalloc peaks per arm. Full receipt function, not mission. Criteria local to this study, defined in harness before timing: parity, >=5% AND >=0.5ms median gain on >=3/6 large profiles and <=5% peak alloc overhead on all 6. Retain passed 0/6 speed and 0/6 memory. Rejoin also no material gain.

| Profile (target) | Baseline ms | Retain ms | Rejoin ms | Retain peak alloc change |
|---|---:|---:|---:|---:|
| ASCII 16KiB | 0.263 | 0.255 | 0.259 | 0% |
| ASCII 128KiB | 2.029 | 2.025 | 2.012 | +8.62% |
| ASCII 512KiB | 8.838 | 8.882 | 8.903 | +8.59% |
| ASCII 1MiB | 18.566 | 18.563 | 18.636 | +8.58% |
| Unicode 16KiB | 0.326 | 0.315 | 0.314 | 0% |
| Unicode 128KiB | 2.636 | 2.561 | 2.577 | +15.91% |
| Unicode 512KiB | 11.269 | 10.744 | 10.977 | +15.91% |
| Unicode 1MiB | 23.337 | 25.462 | 23.879 | +15.91% |
| Markdown 16KiB | 0.585 | 0.561 | 0.556 | 0% |
| Markdown 128KiB | 4.430 | 4.546 | 4.439 | +14.68% |
| Markdown 512KiB | 17.392 | 17.055 | 17.135 | +14.80% |
| Markdown 1MiB | 34.954 | 34.487 | 34.858 | +14.78% |

Peak allocations Python measured excluding prebuilt document, not RSS. For Unicode 1MiB, retain +9.107% time, +15.911% allocations. Best large-profile retain benefit Unicode 512KiB 0.5253ms (4.661%), below relative criterion. Negative result; retain baseline; no threshold or gate change. PR81 unaffected; no rerun of M06 native pagination or R07 composition.

## Reproduction (local scratch, not ARM)

From clean checkout of base SHA, copy exact pinned source and extract suffix/lines using Python. Copy benchmark.py from this evidence directory. Keep no access to real project/credentials. Example shell commands, substitute path to an isolated local checkout:

    python3 - <<'PY'
    from pathlib import Path
    import subprocess
    ref = "35df420162fe4d9c6a5890a8f87c37f2ab6666d8"
    repo = "/path/to/isolated/JARVIS"
    def get(path):
        return subprocess.check_output(["git","-C",repo,"show",ref+":"+path])
    Path("receipt.py").write_bytes(get("tools/m06_l10_receipt_dev.py"))
    guard = get("tools/recovered_skill_guards.py")
    Path("guard.part").write_bytes(guard[guard.index(b"@dataclass(frozen=True)\nclass SourceEvidence:"):])
    lines = get("deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py").splitlines(keepends=True)
    Path("native.part").write_bytes(b"".join(lines[231:264]))
    PY
    python3 -I -B benchmark.py

No integration, deployment, actual authority change, model or Oracle action. Consumer M06: preserve baseline snapshot semantics, no need to reopen unless material new workload/candidate. No new dependency. 
