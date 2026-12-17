# Inputs for an independent Hermes text-only bench (DEV)

This is **not an inference launcher**. It prepares public inputs for a separate, ordinary-user test environment and does not change any existing service. It does not open a socket, start binaries, run Hermes, install Python dependencies, publish a result to production, or qualify the historical tool-using loop.

### Rehearse locally, without infrastructure

From this directory, `python3 stage.py plan` prints the fixed input set without fetching anything. `python3 -m unittest -v test_stage` tests the verifier on synthetic files and actual single-revision Git packs containing synthetic objects. Python 3 and Git are sufficient for staging; that does **not** make this Python installation suitable for running the pinned Hermes application.

### Acquisition and verification (separate from any run)

On a permitted **development** machine, `python3 stage.py fetch NEW_DIRECTORY` explicitly requests approximately 3 GB of public downloads plus source and temporary workspace. It expects a *new* directory, at least 4 GiB available initially, and temporary space for Git; the disk check is not a storage reservation. It refuses to overwrite an existing destination. No model or downloaded binary is executed. Failed fetches can leave incomplete data for inspection and never yield a success receipt. Do not retry into a non-empty directory. On an already staged directory, `python3 stage.py verify DIRECTORY` verifies the archives without external requests. It uses temporary disk space to rebuild and check the Git object store. The fixed release is for Linux ARM64, **not** macOS Intel nor Linux x86_64.

| Input | Anchor |
| --- | --- |
| llama.cpp CPU build b11742 (Ubuntu ARM64) | [release manifest](https://github.com/ggml-org/llama.cpp/releases/expanded_assets/b11742), SHA-256 `263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e` |
| Qwen3.5-4B Q4_K_M | [pinned model](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/blob/8d43d974efc48399cb58957ad49c8b26bf5a109c/Qwen3.5-4B-Q4_K_M.gguf), 3,032,091,584 B; SHA-256 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14` |
| Hermes source | [commit 750c82d](https://github.com/NousResearch/hermes-agent/tree/750c82d8c6ea29fe0d431cd71d4baef86692eb64); shallow, full Git tree for the pinned commit, no working-tree checkout; individual identity checked for `uv.lock` and `pyproject.toml` |

The Git source pack contains repository objects, not installed packages, external LFS payloads or submodule checkouts. Source identity is checked in a fresh bare repository and is tied to the expected commit, not a filename. Archive and GGUF identity use fixed, external SHA-256 values, not hashes first observed during acquisition. This does not certify DNS availability, ABI compatibility, free RAM, or that a native client will receive a model answer.

### Scope of the observed run, 17 December

- All 13 stager tests passed on Linux x86-64, Python stdlib + Git. These include truncation, unexpected commits, mismatched blobs, modified and undersized assets, a disallowed redirect, missing and symlinked input and an end-to-end **fixture** receipt which explicitly stays `NOT_RUN`.
- After the call break, an actual new HTTPS request for the official ARM release, including one retry after an initial timeout, received zero bytes; both connections timed out in about 12 seconds. No ARM tarball was available for checksum verification in this cloud run.
- M02's `client_witness.py` and tests are a separate layer of this kit. Their synthetic tests cannot certify this ARM executable, Hermes runtime dependencies, a real model, or any running service.
- No change on Oracle, Quant, host permissions or main; no production action or inference took place.

A successful staging receipt will still read `"qualification": "NOT_RUN"`. A later independent end-to-end proof requires the genuine client, verified model/server and a single correlated answer in a bench already suitable and authorized for that purpose. This staging script alone never makes that claim.
