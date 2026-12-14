# M04 DEV — native boundary witness for PR71

Reuses prior nine exact Hermes leaf pins (750c82d8c6ea29fe0d431cd71d4baef86692eb64), prior native archive fe49cb38a8bf8d17aca65cfb10975ea39679af2b, and PR71 exact candidate eeab4004816aa84e5312df0f6d18b664352fa513. Separate evidence branch; PR head unchanged. Exact bridge baseline a5dd34b7de4a97eb8915ce704fa5c48c66a226af vs candidate 09840d87ebce6ae7e8c70d9ace38b5295a768e92; test fixture source 3b9bf62bd8b67342c2de6b24ba72cfbe31dc6d13.

Two actual isolated Python 3.13.7 processes on Mac: PID53980 and PID53997, each rehashed 39 Git blobs, real Hermes registry leaf, real JARVIS producer and binding with synthetic in-memory result_reader. Explicit namespace/utils.env_var_enabled shim. Audit rejects subprocess and specified socket/network events, not an OS sandbox. No model or real project.

- Baseline 1/1 witness method exit0: 20/20 invalid projections accepted as expected by the negative witness (10 mutations each for FIND and FIND_MANY).
- Candidate 1/1 witness method exit0: 20/20 invalid projections refused with DOCUMENT_READ_REFUSED; 40/40 valid response comparisons equal exact producer, before and after mutations. Each of 20 scopes: late guard revocation, subsequent dispatch and escaped handler refuse; exactly 4 callback invocations, none after revoke; native registration cleanup checked.
- The 20 are subcases extending existing ten mutations, not twenty new independent unit test methods. No replay of earlier native 12+3+1 method evidence.

Archive b7b01f28b8f19232dd8385d35f8000a8c0dbb75f, SHA256 64276b579783700516475b118dd6693b5574e69a5832cd9bf6341a56d2e26c08, 6 entries (base64→gzip→JSON). Script fdf124067c11ba1f15e49980d6f1fd10b8a131ac, RED witness log 177b9cd6bfcd0c485006d756eac0aaddc6d1dae8, GREEN witness log 7ac7f5291f906b4297856d5f7dcbc1dc0b75e5b6. Inputs exact in manifests; stage driver consumes source bundles of the nine pinned upstream leaves and previously staged semantic RED/GREEN trees. No further source change required for tested boundary.

Not an independent review of own PR. No persistent STOP, independent protected receipt, authorization, real GitHub reader, Oracle or T04/T03 admission. T04 BLOCK; T03 NON_EXECUTED.
