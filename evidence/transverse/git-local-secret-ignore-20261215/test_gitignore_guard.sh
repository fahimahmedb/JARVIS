#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/../../.." && pwd)"
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT
cp "$REPO_ROOT/.gitignore" "$TMP_ROOT/.gitignore"
cd "$TMP_ROOT"

mkdir -p private .ssh docs config var tmp/__pycache__
ignored_files=(
  .env .env.local .env.production.local
  config.env config.env.local
  .npmrc .netrc .pypirc
  private/server.pem private/service.key private/backup.p12 private/backup.pfx
  private/java.jks private/java.keystore private/id_rsa private/id_ed25519
  .ssh/config var/db.sqlite tmp/cache.pyc tmp/__pycache__/module.pyc
)
allowed_files=(
  .env.example .env.template config.env.example .npmrc.example
  docs/config.toml docs/example.py
)

for file in "${ignored_files[@]}" "${allowed_files[@]}"; do
  : > "$file"
done
git init -q

for file in "${ignored_files[@]}"; do
  git check-ignore -q "$file" || {
    echo "FAIL_NOT_IGNORED $file" >&2
    exit 1
  }
done
for file in "${allowed_files[@]}"; do
  if git check-ignore -q "$file"; then
    echo "FAIL_UNEXPECTED_IGNORE $file" >&2
    exit 1
  fi
done

echo "PASS_SYNTHETIC_GITIGNORE_CASES=$(( ${#ignored_files[@]} + ${#allowed_files[@]} ))"
echo "IGNORED=${#ignored_files[@]}"
echo "ALLOWED=${#allowed_files[@]}"
