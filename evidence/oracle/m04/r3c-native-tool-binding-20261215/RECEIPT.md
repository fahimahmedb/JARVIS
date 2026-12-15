# M04 — composition M03 R3c → contrôleur M04 → liaison outil documentaire

Date: 2026-12-15. Statut: PASS_SCOPE_M04_M03_R3C_NATIVE_TOOL_BINDING_FIXTURE_COMPOSITION / NO_CHANGE_REQUIRED_M04_GUARD_INTERFACE.

## Pins
- Main source snapshot: b6efae1fdc6cbc9824930b95c6a68a7d07e8cc13.
- M03 PR20 candidate: 4ec8800c1a2054b80ae2b279cf378afd3f4218b7; guard blob 12f113cfd7aa3d6e563eb3f501aa8be093c040c9.
- M04 controller blob 044a820bccb84ff87db9744c21e6953feddf1538.
- M04 bridge blob e77afaed5b0722eb708af82a577d1851cda19d8b; exact bind_document_tool function source lines 292–370, fragment SHA256 f800e072290885a2387b3abb02fe6b29b0f825afdf4c06616ec1056ad5e5c551.

## Executed test
Python 3.13.5, isolated local scratch, exit 0. Runner: fixture/test_bind_compose.py (SHA256 7edcc7a941a5638fb219d467d2d982fa63c5760185b315e6e128fb54008b991b). Terminal: fixture/terminal-bind-v3.log (SHA256 cf442f6251974d78c3a521a5928273cd06c821076e0a25ea9c27548645eb56cb).

The exact M03 strict_bound_read guard copy feeds the exact M04 guarded_document_controller source copy; the exact bind_document_tool function fragment from the pinned M04 bridge is exercised with a fake registry. 17 assertions passed: nominal registration/read, STOP changing during a read, post-read refusal, sticky revocation after STOP restoration, session-scope mismatch refusal, deregistration on exit, and refusal of escaped handlers after both scopes close. No additional GET after sticky revocation.

## Scope and limits
The SQLite board, process IDs/fingerprints, OWNER receipt, STOP and reconciliation callbacks are synthetic. Registry, transport, reader, DocumentGrant and document_result/_request/_checked_projection dependencies are test doubles. This is not a native Hermes registry test, not a real process/STOP/credential test, not a real GitHub read, not a T03/T04 admission, and not a production or economic qualification. It does not lift any STOP or BLOCK. No change to main, PR20 or PR86.

Decision: the M04 callback seam already accepts the R3c strict boolean guard; no adapter or M04 product patch is justified by this fixture. Real T03/T04 remains blocked on effective read-only identity, independently admitted controller/STOP, exact grant and OWNER admission.
