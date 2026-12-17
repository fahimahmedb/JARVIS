#!/usr/bin/env python3
"""Stage trusted public inputs; never start a model, tool, or service."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

REV = "750c82d8c6ea29fe0d431cd71d4baef86692eb64"
MODEL_REV = "8d43d974efc48399cb58957ad49c8b26bf5a109c"
SOURCE = "https://github.com/NousResearch/hermes-agent.git"
SOURCE_PACK = "hermes-source.pack"
BLOBS = {"uv.lock": "274f123cf618acc6ca87aaa55376dfb6f7abda34",
         "pyproject.toml": "8eeec941399dffb987df30cbb8ada7cd7b6cdabf"}
ARM = "llama-b11742-bin-ubuntu-arm64.tar.gz"
GGUF = "Qwen3.5-4B-Q4_K_M.gguf"
ASSETS = {
    ARM: ("https://github.com/ggml-org/llama.cpp/releases/download/b11742/" + ARM,
          "263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e", None, 32 << 20),
    GGUF: ("https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/" + MODEL_REV + "/" + GGUF,
           "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14", 3032091584, 3032091584),
}

def regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("not a regular input: " + path.name)
    return os.fdopen(fd, "rb")

def stream(src, digest, exact, limit, sink=None):
    h, count = hashlib.sha256(), 0
    while True:
        chunk = src.read(1 << 20)
        if not chunk:
            break
        count += len(chunk)
        if count > limit:
            raise ValueError("input exceeds the fixed limit")
        if sink is not None:
            sink.write(chunk)
        h.update(chunk)
    if (exact is not None and count != exact) or h.hexdigest() != digest:
        raise ValueError("size or SHA-256 mismatch")
    return {"bytes": count, "sha256": digest}

class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise ValueError("non-HTTPS redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def download(dest, name, spec):
    url, digest, exact, limit = spec
    opener = urllib.request.build_opener(HTTPSRedirect())
    request = urllib.request.Request(url, headers={"User-Agent": "jarvis-public-artifact-stager/1"})
    with opener.open(request, timeout=30) as src, (dest / (name + ".partial")).open("xb") as sink:
        stream(src, digest, exact, limit, sink)
    os.rename(dest / (name + ".partial"), dest / name)

def git(repo, args, stdin=None, stdout=None, data=None, timeout=120):
    # Fresh bare object store only; no hooks, cwd repositories or personal Git config.
    env = {"PATH": os.defpath, "HOME": str(repo.parent), "LC_ALL": "C",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0",
           "GIT_NO_REPLACE_OBJECTS": "1"}
    cmd = ["git", "--git-dir=" + str(repo), "-c", "core.hooksPath=" + os.devnull] + args
    return subprocess.run(cmd, check=True, env=env, stdin=stdin, input=data,
                          stdout=subprocess.PIPE if stdout is None else stdout, timeout=timeout).stdout

def source_id(repo, rev, blobs):
    if git(repo, ["cat-file", "-t", rev]).strip() != b"commit":
        raise ValueError("missing pinned commit")
    for path, oid in blobs.items():
        if git(repo, ["rev-parse", rev + ":" + path]).decode().strip() != oid:
            raise ValueError("pinned source file does not match: " + path)

def verify_pack(path, rev=REV, blobs=None):
    blobs = BLOBS if blobs is None else blobs
    with tempfile.TemporaryDirectory() as tmp, regular(path) as src:
        repo = Path(tmp) / "check.git"
        git(repo, ["init", "--bare", "--quiet", "--template="])
        git(repo, ["index-pack", "--stdin"], stdin=src, timeout=600)
        # Expected shallow boundary: all trees/blobs for this commit must exist;
        # its ancestry is intentionally NOT included in this single-revision pack.
        (repo / "shallow").write_text(rev + "\n", encoding="ascii")
        source_id(repo, rev, blobs)
        git(repo, ["fsck", "--full", "--strict", "--no-reflogs", rev], timeout=600)
    return {"commit": rev, "pinned_blobs": blobs, "scope": "single-revision Git objects"}

def pack_source(dest):
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "source.git"
        git(repo, ["init", "--bare", "--quiet", "--template="])
        git(repo, ["-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
                   "fetch", "--quiet", "--no-tags", "--depth=1", SOURCE, REV], timeout=600)
        if git(repo, ["rev-parse", "FETCH_HEAD"]).decode().strip() != REV:
            raise ValueError("unexpected upstream revision")
        source_id(repo, REV, BLOBS)
        partial = dest / (SOURCE_PACK + ".partial")
        with partial.open("xb") as out:
            git(repo, ["pack-objects", "--revs", "--stdout"], stdout=out, data=(REV + "\n").encode(), timeout=600)
    verify_pack(partial)
    partial.rename(dest / SOURCE_PACK)

def verify(dest):
    if dest.is_symlink() or not dest.is_dir():
        raise ValueError("expected an ordinary input directory")
    items = {}
    for name, (_, digest, exact, limit) in ASSETS.items():
        with regular(dest / name) as inp:
            items[name] = stream(inp, digest, exact, limit)
    return {"public_inputs_verified": True, "qualification": "NOT_RUN",
            "model_started": False, "dependencies_installed": False, "files": items,
            "hermes": verify_pack(dest / SOURCE_PACK)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "fetch", "verify"))
    parser.add_argument("directory", nargs="?", type=Path)
    args = parser.parse_args()
    if args.action == "plan":
        print(json.dumps({"assets": ASSETS, "source": SOURCE, "revision": REV, "qualification": "NOT_RUN"}, indent=2))
        return
    if args.directory is None:
        parser.error("a directory is required")
    if args.action == "fetch":
        dest = args.directory
        dest.mkdir(mode=0o700, exist_ok=False)
        if shutil.disk_usage(dest).free < (4 << 30):
            raise ValueError("less than 4 GiB free before staging")
        pack_source(dest)
        for name, spec in ASSETS.items():
            download(dest, name, spec)
    print(json.dumps(verify(args.directory), sort_keys=True, indent=2))

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        # Never echo HTTP redirects containing provider-signed query strings.
        print("staging failed (%s); no qualification was run" % type(exc).__name__, file=sys.stderr)
        sys.exit(1)
