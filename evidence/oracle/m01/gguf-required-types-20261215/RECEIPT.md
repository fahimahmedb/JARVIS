# M01 — GGUF required metadata type guard

**Status: `PASS_LOCAL_CANDIDATE / REVIEW_REQUIRED`.** DEV-only, isolated from Oracle and all shared services.

## Subject and isolation

- PR base snapshot: `b6efae1fdc6cbc9824930b95c6a68a7d07e8cc13`; current `main` at last reconciliation: `ef62ddc8e85b41f7a168044410ff09cee158edb1`.
- Source baseline `tools/m01_gguf_vocab_metadata.py`: blob `836942112f54a7a1f3d7e3eab69504ffea4fc32d`.
- Test baseline `tests/test_m01_gguf_vocab_metadata.py`: blob `e24e534acdad9a7eaaaa5a72739edc818175ac58`.
- Candidate source: blob `8db9b2bc8caec50b134bd8c103072124d67049da`.
- Candidate tests: blob `088083c56fe65863150cfc848682804e59eea28d`.
- Active M01 PRs #83, #84 and #85 were inspected; their changed paths do not overlap this tool/test pair. No open GGUF PR was found.
- The isolated work changes only the GGUF metadata parser, its unit tests and one append-only M01 status entry in `ETAT.md` on this PR branch. `main` and all shared runtime/resource state remain untouched; the prior M01 thread's activity remains UNKNOWN.

## Primary source contract

The pinned llama.cpp source is `ggml-org/llama.cpp@4c3c5810f87efe177949f1b85ae509d38a2a311f`.
- `src/llama-model-loader.cpp` lines 133–139 maps `std::string` to `GGUF_TYPE_STRING`; lines 165–172 rejects a different metadata type.
- `src/llama-vocab.cpp` line 2194 loads `tokenizer.ggml.model` as a string.
- `src/llama-vocab.cpp` lines 2719–2727 requires `tokenizer.ggml.tokens` to be `GGUF_TYPE_ARRAY` with `GGUF_TYPE_STRING` elements.

## Reproduction and correction

The baseline accepted three malformed synthetic fixtures: wrong type for `general.architecture`, wrong type for `tokenizer.ggml.model`, and a token array with non-string elements. The new guard enforces the exact required types before accepting the derived artifact. No broader GGUF schema, model quality, vocabulary semantics or native execution claim is added.

- RED: 6 methods, 3 failures, 0 errors; all five pre-existing methods passed.
- GREEN: 6 methods, 0 failures, 0 errors, 0.003 s on Python 3.13.5.
- The existing no-tensor-read assertion remains green: the stream ends at the metadata boundary; descriptor/data sentinel bytes are not consumed.

## Counterexample challenge

A synthetic optional GGUF bool metadata value encoded as `0x02` is accepted by the candidate. This was challenged against the exact pinned upstream reader rather than rejected speculatively: `ggml/src/gguf.cpp` lines 316–323 reads an `int8_t` and assigns `tmp != 0`; line 601 dispatches `GGUF_TYPE_BOOL` through that reader. The pinned runtime therefore also treats nonzero as true. Python 3.13.5 targeted run against candidate source blob `8db9b2bc8caec50b134bd8c103072124d67049da`: 193 metadata bytes consumed, tensor sentinel left unread, `qualified=false`. **Decision: `NO_CHANGE_REQUIRED` for this counterexample**; no bool restriction was added because it would diverge from the pinned reader.

## Boundaries

- No model or tensor data was loaded; no native tokenizer or inference was executed.
- No Oracle/AMD/Mac host, Quant service, runtime process, permission, service, model/network call, purchase or external project was touched. GitHub API was used only to read/publish repository objects.
- `qualified=false` remains unchanged. This is parser correctness only, not a model or runtime qualification.
- The `ETAT.md` entry exists only on this isolated PR branch; `main` remains unchanged. No merge or promotion is included; do not infer old-thread cessation or shared-state quiescence.

## Next action

Independent review of the exact PR HEAD, then a separate re-read of current `main` and `ETAT.md` before any integration or state consolidation. No auto-approval or merge by the author.
