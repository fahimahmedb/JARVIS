#!/usr/bin/env bash
# OWNER-run staging only: exact public artifacts, no system install or activation.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")"
MODE="$1"
test "$MODE" = source-only || test "$MODE" = source-and-qwen
test "$(hostname)" = quant-p0-targer
test "$(uname -m)" = aarch64
test "$(id -u)" -ne 0
for tool in git curl python3 sha256sum timeout; do command -v "$tool" >/dev/null; done
test "$(df -Pk . | awk 'END {print $4}')" -ge 18000000
echo "=== ORACLE REUSE PREFLIGHT ==="
date -u +%FT%TZ
hostname
uname -m
nproc
free -h
df -h .
python3 --version
for tool in uv docker podman cmake cc; do command -v "$tool" || true; done
systemctl show quant-local-model.service quant-research-worker-v2.timer -p Id -p ActiveState -p MainPID
BASE="$(mktemp -d "$HOME/jarvis-reuse.XXXXXXXX")"
echo "ACQUISITION_DIR=$BASE"
exec > >(tee "$BASE/acquire.log") 2>&1
trap 'rc=$?; echo "ACQUISITION_EXIT=$rc"' EXIT
cd "$BASE"
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 GIT_LFS_SKIP_SMUDGE=1
HERMES_SHA=750c82d8c6ea29fe0d431cd71d4baef86692eb64
git init -q hermes-source
git -C hermes-source remote add origin https://github.com/NousResearch/hermes-agent.git
timeout 600 git -C hermes-source -c core.hooksPath=/dev/null -c fetch.fsckObjects=true fetch --depth 1 origin refs/tags/v1.0.2
test "$(git -C hermes-source rev-parse 'FETCH_HEAD^{commit}')" = "$HERMES_SHA"
timeout 180 git -C hermes-source -c core.hooksPath=/dev/null checkout --detach "$HERMES_SHA"
test "$(git -C hermes-source rev-parse HEAD)" = "$HERMES_SHA"
for item in \
  'LICENSE 6dd14de3f2831fa3022aaa0ac8012d103cf18fd4' \
  'pyproject.toml 8eeec941399dffb987df30cbb8ada7cd7b6cdabf' \
  'uv.lock 274f123cf618acc6ca87aaa55376dfb6f7abda34' \
  'scripts/install.sh 2805a177cd2bf15b10d85b514af488a08a9543da'; do
    read -r path expected <<< "$item"
    test "$(git -C hermes-source hash-object "$path")" = "$expected"
done
test -z "$(git -C hermes-source status --porcelain --untracked-files=no)"
echo "PASS_HERMES_SOURCE_IDENTITY $HERMES_SHA"
du -sh hermes-source
test "$(df -Pk . | awk 'END {print $4}')" -ge 15000000
curl -q --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 120 --max-filesize 16705348 'https://github.com/astral-sh/uv/releases/download/0.13.15/uv-aarch64-unknown-linux-gnu.tar.gz' -o uv-arm64.tar.gz
test "$(stat -c %s uv-arm64.tar.gz)" = 16705348
printf '%s  %s\n' 9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767 uv-arm64.tar.gz | sha256sum --check
echo "PASS_UV_ARM64_ARCHIVE_IDENTITY"
if test "$MODE" = source-and-qwen; then
    test "$(df -Pk . | awk 'END {print $4}')" -ge 15000000
    mkdir models
    WEIGHT=models/Qwen3.5-4B-Q4_K_M.gguf
    curl -q --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 1800 --max-filesize 3032091584 'https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/8d43d974efc48399cb58957ad49c8b26bf5a109c/Qwen3.5-4B-Q4_K_M.gguf' -o "$WEIGHT.part"
    test "$(stat -c %s "$WEIGHT.part")" = 3032091584
    printf '%s  %s\n' 217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14 "$WEIGHT.part" | sha256sum --check
    mv "$WEIGHT.part" "$WEIGHT"
    echo "PASS_QWEN_WEIGHT_IDENTITY"
fi
df -h .
echo "PASS_ACQUISITION_NO_INSTALL_NO_ACTIVATION"
