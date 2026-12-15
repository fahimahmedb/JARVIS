# R07 — modern native sync to actual SQLite (DEV only)

Claim #7718296020, independent follow-up #7718262410. Reused predecessor archive at 2cc41887c81bb023ce25bd9fc3efce39de6417d9, gzip SHA256 2b17309c862e5067d90617110a0165839bbf46140d76a473307be41b6004d90b; setup prefix SHA256 00d4baf437f1cfcbc807769a382115948655660b3f466050bcd2f212bf4e78a7. Its four test methods were not executed. Actual SQLite and native SQL helpers inherited, fresh temporary DB for each new method.

## Source and execution

Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. New selected native ASTs/classes, exact repository method and constants:
- agent/session_persistence.py 2c8bd69ba02e58a0e3d3e1a554d59d91822eb8ae
- agent/conversation_compression_archive.py 78be83617105ed1a8eb1e2da17363a3c2f8c6936
- persistence/conversation/messages.py 3678481938cf18b857cd0309a7703e59902da9b0
- persistence/sqlite/conversation/messages.py 817fb80d474b5097b2baffd10dc12e5b209d0a10
- persistence/sqlite/conversation/_errors.py 8e3772465a90838be2e2e0aa8f9c709dbbf7e0fc
- persistence/core/errors.py b5ec8faf42ddcec9b911e778174d07a05c917ca0
- agent/message_metadata.py 96f722ab13ad6b8541d0ecddc07d634377db3a69
- session_rules/turns.py e72ab8a1275824710f625e6b9cc1a6f624990321
- persistence/sqlite/_state/errors.py acd151ff3b68503e95c5fe07d12237528f5536a1

Exact 29 selected function/class ASTs + repository method (SHA256 2052fe3a6cbc389e4ebfcde1fb8cec3637e0489087a2e8a125b3faacc7521dac), not full modules. Exact bodies unchanged, postponed annotations. Native sync_rewritten_tool_rows, _db_flush_row, held_message, HeldMessage, NewMessage.from_live, PrunedRowChange, _message_dict, _pruned_original, repository rewrite_pruned_rows, lower SQL rewrite and actual typed stale error translation used. Archive logs individual SHA256. Actual SQLite3.50.4 Mac Python3.13.7 PID63285, 3/3 unittest 0.102s exit0, own scratch removed. Real database transactions and second writer. Previous setup limitations retained: custom holder, agent_interface/store holder constructor, general translated() context facade, identity/ancillary hooks, unused error classes and ordinary string tool roles. Actual StoreHolder, full persistence assembly, full agent, real lease, migrations and provider transport not tested. No existing DB or spill accessed.

## Executed results
- Modern sync returns 2 then 1 rewritten rows. Actual CAS stamps from native repository result propagate to in-memory dictionaries; second rewrite succeeds with new stamp. Unchanged and unpersisted rows filtered. Active row ids preserved, original twins retained.
- Real second connection changes one row, actual low-level PruneRowStaleError translated by native refusals into actual PruneRowStale, sync returns 0. Newer stored generation unchanged, no archived twins, old in-memory CAS stamps retained; altered in-memory content is not a successful write.
- Conflicting before/replacement row id and snapshot name B while HeldMessage names A: only A is rewritten, B unchanged, new snapshot is read-back A's. Exactly one twin. Demonstrates identity precedence in this synthetic modern adapter route, not a general authorization guarantee.

PASS_SCOPE_R07_MODERN_SYNC_SQLITE_DEV_ONLY. Next independent seam: native batch-budget finalization connected to this modern SQL path, no repeated low-level or modern methods. No product delta, no new authority, retry, gate, activation or promotion. T04 BLOCK/T03 NON_EXECUTED. Separate reviewer required. Main advanced through other owners while support branch remains isolated; no change to main or ETAT by R07. No Oracle/Quant/project/model/cost/rights.

Archive gzip SHA256 14f1d6dea5a310504899d77acef1ba38e6c1ae7e3fbcc3a394d4f68fb1c31994, base64(gzip(JSON map extension.py,adapter.json,terminal.log)). Reconstruct previous archive, split script.py once immediately before "            class Tests(unittest.TestCase):" and verify prefix hash above; concatenate exact extension.py, execute with PAYLOAD=previous payload.json, ADAPTER=adapter.json. No previous test replay.
