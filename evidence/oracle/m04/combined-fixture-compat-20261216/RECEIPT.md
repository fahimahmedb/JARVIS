# M04 — DEV-only combined candidate fixture compatibility

Date: 2026-12-16. Verdict: FINDING_M04_COMBINED_FIXTURE_INCOMPATIBILITY / PASS_SCOPE_M04_NATIVE_FIXED_JSON_FIXTURE_FEASIBILITY / PARK_COMBINED_INTEGRATION.

## Exact inputs and decision
- main at start and recheck: `750e573d2d42a0fa229253eb722f3e03333820ee`; ETAT blob `4b344313e07b6df5be135bc492f6c2196671c619`.
- Controller candidate `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, receipt blob `1c99ad518d92404ac68631d6b9a8078bc75ca69f`, controller blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, maintained test blob `4aca563e93969bab07b9b9713072bf7b6648f237`.
- PR93 open/draft/non-merged, HEAD `6f42db654c533fe81f876b175b77271d8364305e`; transport blob `d264b858568b4c0dbaf33493d14448618c43ab6b`, integrity test blob `7ff2570c07cb5ba64891ffac9360be40d9b47f8d`.
- Main reader test `tests/test_m04_github_reader.py` blob `a9bc739cba5fba73f6582f46c9c63b0e000487d9`, GhGetTests.executable lines 155–159. Controller candidate test lines 22–31. Both create executable scripts beginning with #!. PR93 explicitly rejects this format. Its positive integrity fixtures copy a native executable; they do not establish compatibility of the other maintained suites.
- Controller candidate compare to main: 16 ahead / 17 behind; PR93 compare: 12 ahead / 72 behind. Their listed changed paths do not overlap, but absence of textual conflict does not imply functional compatibility.

## Executed isolated witness
Existing PR93 source was fetched by exact commit. Full Git blob recomputed in JS matched `d264b858568b4c0dbaf33493d14448618c43ab6b`. The exact lines 42–98 were materialized in a fresh /tmp scratch as guard.py; `git hash-object` matched `a664205e3498a64a54ad864f8aaec12ccaa5fad4`. The two script fixtures reproduce the maintained fixture formats, not the complete test bodies. Native positive control reuses PR93's /usr/bin/true approach. Additional feasibility test is a minimal compiled fixed-JSON program with no credential environment. It does not imitate GH or communicate externally.

Executed with Python 3.13.5 UID 0, preexisting cc, `cc -std=c99 -Wall -Wextra -Werror -O2 native_fixture.c -o native-fixture`, `python3 -I -B witness.py`. Shell exit 0.

```text
guard_fragment_git_blob=a664205e3498a64a54ad864f8aaec12ccaa5fad4
python=3.13.5 uid=0
PASS_REFUSES_EXISTING_CONTROLLER_FIXTURE_FORMAT
PASS_REFUSES_EXISTING_GITHUB_READER_FIXTURE_FORMAT
PASS_EXISTING_PR93_NATIVE_CONTROL
PASS_NATIVE_FIXED_JSON_FIXTURE_ACCEPTED
PASS_REAL_CHILD_FIXED_JSON_NO_CREDENTIAL_ENV
5/5 PASS; full maintained suites NOT EXECUTED; no GH or network calls
witness_sha256=1661c0c249e5512ac5dce1383aaa7053d585198250cad8c5b83f21104f5b0418
native_fixture_source_sha256=7b41d6eaf46ea6da892e6d6fe64a3a9715cd8bfa6a5e9d6bd5c486cf0731cadc
cleanup=trap EXIT
```

## Exact local witness source (reconstruction; hashes above)
```python
import json, os, stat, sys, shutil, subprocess
from pathlib import Path
root=Path(__file__).parent
exec(compile((root/'guard.py').read_bytes(), 'guard.py', 'exec'))
print('python='+sys.version.split()[0], 'uid='+str(os.getuid()))
# Reproduce the file format of the two maintained fixture writers, not their full test bodies.
for name, suffix in [('controller', '\nimport sys,json,pathlib,os\n'), ('github-reader','\nprint("{}")\n')]:
    path=root/name
    path.write_text('#!'+sys.executable+suffix)
    path.chmod(0o700)
    assert _trusted_executable(path) is None
    print('PASS_REFUSES_EXISTING_'+name.upper().replace('-','_')+'_FIXTURE_FORMAT')
# Existing PR93 native-copy positive control.
control=root/'native-control'
shutil.copyfile('/usr/bin/true', control)
control.chmod(0o700)
assert _trusted_executable(control)==control
print('PASS_EXISTING_PR93_NATIVE_CONTROL')
# Isolated feasibility check: native offline fixture with fixed JSON, no token or network.
native=root/'native-fixture'
native.chmod(0o700)
assert _trusted_executable(native)==native
print('PASS_NATIVE_FIXED_JSON_FIXTURE_ACCEPTED')
r=subprocess.run([str(native)],env={},capture_output=True,timeout=2,check=True)
assert json.loads(r.stdout)=={'fixture':'offline-only','value':7} and not r.stderr
print('PASS_REAL_CHILD_FIXED_JSON_NO_CREDENTIAL_ENV')
print('5/5 PASS; full maintained suites NOT EXECUTED; no GH or network calls')
```
```c
#include <stdio.h>
int main(int argc, char **argv) {
    (void)argc;
    (void)argv;
    puts("{\"fixture\":\"offline-only\",\"value\":7}");
    return 0;
}
```

## Limits and next action
No full-package or complete maintained test execution, no real GH child, credential, network, Oracle, project read, model, runtime, permission mutation, STOP change, activation or admission. The native prototype only establishes fixed-output child feasibility in this environment, not a complete replacement fixture or portable compiler availability. No changes to either candidate, main or ETAT; former chat cessation UNKNOWN. Evidence-only branch intentionally separate.
Preserve PR93 protection. Adapt the two existing test fixtures in their owner-controlled integration lot, preserving process/response assertions, then execute the complete maintained controller/reader/integrity suites on the exact combined checkout. Do not count this 5/5 as package qualification. BLOCK_M04_SOURCE_READER_COMPATIBILITY, T03 NON_EXECUTED and T04 BLOCK_REAL_M04_ADMISSION remain unchanged. No independent review claimed.
