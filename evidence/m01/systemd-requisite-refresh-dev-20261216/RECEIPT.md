# M01 — fresh-base systemd prerequisite candidate (DEV only)

Decision: PASS_SCOPE_SYSTEMD_FRESH_BASE_BLOB_COMPOSITION / PARK_TEST_CONSUMPTION_DISTINCT_REVIEW_AND_RUNTIME_ADMISSION.

Parent main ac0f098d81e931ec647296857dd318aac7a87965, tree 328e383fd8efc9e485e876f69f0177aa8ed62c41; PR101 source bc6d8b8f2929a4e708b822c7e447108290ced89e, tree ef1879e2071dfc8919efbc6792e79b123ea8add3; common base 8066db88b244ffcc6cfc25a9bd2bf96dd130f06a, tree c5ee82803d166dda716bc55c0fd36969ca3bfa2c. PR101 observed 8 ahead/260 behind and OPEN/DRAFT, mergeable=false. Four non-ETAT changed paths have exact matching ancestor/main entries by blob/mode, including absence. Reuse those four existing blobs and their modes on the pinned main. Preserve ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03 and timer 0e25a087894f8f706ddac059f0e830633ba0b5ed exactly. No tracked workflows in pinned main.

Service old e51f3c0b0c79c14136cf5a3c15171c80fdeea22b; candidate b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187. Existing original test 5724c552f43a2b84c587836482d40739348f7bbf, log 51eb8b851c47b38752aa7f3255e3d0aab47110bc and receipt ddba79b9593232f21d3a88d48d0a5e6a0a076a1c are reused, not executed again. Their result is limited to the direct prerequisite and static parse; not an effective host activation-policy proof.

Preserve all open test-only addenda and their gates (PR108, 111, 112, 113, 114, 115, 120). Their consumption/integration and distinct review are still PARK, including list-valued/lifecycle/drop-in/install-graph cases and unreadable inspection. No reproduction of exploit, no new test execution. This isolated branch only refreshes the already tested unit blob, not a fully qualified service policy. Effective host unit, drop-ins and live state remain UNKNOWN; Oracle reports OFFLINE. No service manager, model, Oracle, Quant, SSH, permission, STOP, install, deployment, merge or activation touched. Old chat status UNKNOWN.

Next: distinct review of fresh-base unit and reconciliation of applicable test addenda, without changing their gates; confirm actual host policy by admitted read-only inspection after device availability. Never use this candidate to start a service before admission.
