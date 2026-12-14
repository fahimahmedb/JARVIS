# R07 — native message/callback and store-facade seam (DEV only)

Claim #7717721050, after other R07 scoped terminal #7717700121. Predecessor own lot #7717694176, 3bcec6859814162f4fb8935e2124a9956583f7f6. No replay of PR75/76, R09 benchmark, D02 or prior document projection/budget test. Independent synthetic JSON is deliberately NOT a valid M04 document wire; this increment isolates the executor/store seam.

## Exact subject / execution

Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. GitHub source blobs fetched:
- tools/results.py 2796527c54b66dcafc82e917ca5df4aa5d57b0e0 (full source executed; local Git blob rehash pre/post).
- agent/tool_executor.py e94cc397f6688253036b3d2935c7e59bc5f405b1
- agent/tool_dispatch_helpers.py c7a5e0dc2ca4878f9b2ab243f532a5ee567da0a4
- agent/session_persistence.py 2c8bd69ba02e58a0e3d3e1a554d59d91822eb8ae
- agent/message_metadata.py 96f722ab13ad6b8541d0ecddc07d634377db3a69

For last four sources: selected exact function ASTs, not entire modules; 15 fetched excerpts with SHA256 in archived log, code and exact excerpt text archived. Function bodies unchanged, postponed annotation evaluation. Native _commit_tool_result, _flush_session_db_after_tool_progress, _emit_tool_complete_and_risk, _finalize_tool_batch, make_tool_result_message and sync_rewritten_tool_rows executed. Driver explicitly follows native caller committed-is-None gate (not full sequential/concurrent dispatch). Agent, content-for-active-model identity, timestamp, redaction, metadata/hooks, registry/context, DB row mapping, lock, marker, legacy store writer, lease failure and environment facades explicit in harness. No actual provider body, actual storage implementation, session DB, lease or native end-to-end admission tested. Native untrusted wrapper not exercised for another tool class. Audit hook diagnostic rejects socket/subprocess and outside-scratch opens for writes; not OS sandbox proof.

Mac private scratch PID62454 Python3.13.7 x86_64, primary exit0 (connector runtime 0.40s). PASS_SCOPE_R07_NATIVE_MESSAGE_CALLBACK_STORE_FACADE_DEV_ONLY and PASS_OWN_SCRATCH_REMOVED. 4 distinct cases, 10 commit attempts (1+4+4+1), not counted as prior tests.

## Observations

- Oversized synthetic JSON raw 12504 chars -> message 2208 chars; own archive bytes exact. Complete callback retains raw digest; flush occurs first, stored facade row equals message.
- Four individually below threshold synthetic results, total 20972 chars -> 14898 after finalization. Two changed messages, native sync calls legacy writer facade; successful write yields facade rows equal final memory, original content kept in simulated archive; complete callbacks remain raw.
- Same input with injected TurnLeaseLost: final memory still 14898; two changed facade durable rows retain originals, complete callbacks still raw. Not a real lease failure or demonstrated production defect. Native sync explicitly catches the loss; do not infer persisted final content solely from callback or in-memory message.
- Initial flush returns False: native commit returns None, incremental failure flag set; 0 durable facade rows and 0 completion/progress callbacks; 1 in-memory appended row. Driver stops as caller branch specifies.

## Handoff

Reuse three distinct boundaries: producer raw / message after budget / actual durable and outbound observations. Failed flush and failed rewrite are not equivalent; no new gate, retry, archive access, permission, threshold or architecture proposed. Real storage/transport, actual visibility, replay and mission effect remain UNKNOWN. T04 admission BLOCK; T03 NON_EXECUTED. Independent review of this evidence required. No Oracle, real project, real model, product change, activation, merge, main/ETAT, new cost or rights. No background work. First publish attempt stopped before any write because fetch_commit response has no nested tree; reused previously verified tree 679d61363d56715c1135d6e78306332fee3eed74, no test replay.

Primary archive gzip SHA256 2f12ea0ec4705c39edba03f54cf2e0e70d8e9f773e76815edbeaa602ec4dffe6. Base64 file contains script.py, exact excerpts and terminal.log; reconstruct PAYLOAD from archived excerpts, the five pins above and exact results.py source, then execute script in an isolated fresh Python process (not against existing runtime). Archive is diagnostic and independent review artifact.
