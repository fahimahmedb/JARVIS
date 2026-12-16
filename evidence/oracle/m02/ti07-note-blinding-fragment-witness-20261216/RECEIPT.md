# M02 — TI07 initial-rater note-blinding fragment witness

Date: 2026-12-16. Role: M02 intelligence. Synthetic isolated DEV, not adoption.
Status: PASS_SCOPE_TI07_NOTE_BLINDING_FRAGMENT_WITNESS / FINDING_MISSING_OR_FALSE_ATTESTATION_ACCEPTED_BY_ORIGINAL_SLICE / PARK_FULL_CANDIDATE_INTEGRATION_AND_REAL_REFERENCE_PROVENANCE.

## Sources
- Base main ac0f098d81e931ec647296857dd318aac7a87965, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03.
- M02 test strategy docs/oracle/m02/04_STRATEGIE_TESTS.md blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0, requires initial raters blind to other raters' notes.
- Candidate v3 536b0b315455279a0bcf7622c1da4eb175dcd985, candidate_v3.py blob 8478b49e4f6204508488ba666257b5529151bd05.
- Prior static review ce04e875a8455ace4ae851a0e0926a1f90523b3f explicitly marks counterexample planned, not executed. This lot executes only that missing fragment experiment.
- Before creation, no matching note-blinding witness branch was found; old chat activity UNKNOWN. Existing source/candidate branches unchanged.

## Exact fragment and experiment
The witness copies SHA regex, good(), valid_id_set() and the original rater precheck lines 191–202, adds an explicit PASS_RATER_SLICE return and supplies authors as a synthetic prevalidated set. Four exact text checks executed against both uploaded witness and pinned GitHub source all matched. No full v3 execution and no existing v3 regression suite replayed.
Candidate guard delegates to the original slice, then requires other_rater_notes_hidden is True for each initial rater. Missing/false/malformed attestation produces existing UNKNOWN_INDEPENDENT_BLIND_RATERS. This is a proposed synthetic field to represent an existing requirement, not an adopted schema or proof of authentic blinding. The adjudicator is not included; its separate strategy and guards remain untouched. No alteration to critical failure precedence or any other packet check proposed.

## Actually executed
CPython 3.13.5 Linux 6.18.64 x86_64.
python3 -I -m py_compile witness.py; python3 -I -S -B witness.py; both exit 0.
- Legacy two-rater packet without the field: original slice accepts; new guard UNKNOWN.
- Explicit true on both initial raters: nominal slice PASS.
- 14/14 missing, visible, null or malformed types on either rater: original slice accepts; candidate returns UNKNOWN.
- Three initial raters: 2/2 controls confirm all must attest, not just first two.
- 8/8 preexisting negative controls preserved (author overlap, human/qualified/identity/variant/blind/independence false, malformed receipt).
No actual note exposure, evaluator, human, model, runtime or level claim.

## Evidence
witness.py blob dc8760e29dc29ad3c079c3f3ced67f73fc36749b SHA-256 1b910830400301adcbbdde0324d87f53583812be410268482614ac0ddc710b04.
run.log blob 50ae6473ecb5f83c309743548896f1dac4c65897 SHA-256 682ce25156ee48cd3b2b4237f65a88cd693052173f1ec24c7a492c47908ec15c.
Both exact blobs verified after upload; four source-fragment text comparisons PASS.

## Decision and next
Keep v3 PARKED; full candidate composition, distinct review, explicit protocol receipt and real reference custody are prerequisites to adoption. No added threshold, final/holdout, authentic human attestation, model, Hermes/Qwen, Oracle, Quant, project, permissions, service, network execution, cost, activation or merge. C2 STOP / NON_EXECUTED; no hidden/refused work accessed or replayed. No independent reviewer identity or formal APPROVE claimed.
