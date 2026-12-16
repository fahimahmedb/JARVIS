#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

git -C "$work" init -q
cp "$root/.gitignore" "$work/.gitignore"
cd "$work"
mkdir -p nested
names=(id_ecdsa id_dsa id_ed25519_sk id_ecdsa_sk)
failures=0
private_pass=0
public_pass=0
for name in "${names[@]}"; do
  printf 'synthetic-only\n' > "$name"
  printf 'synthetic-only\n' > "nested/$name"
  printf 'public synthetic key\n' > "$name.pub"
  printf 'public synthetic key\n' > "nested/$name.pub"
done
for name in "${names[@]}"; do
  for path in "$name" "nested/$name"; do
    if git check-ignore -q "$path"; then
      printf 'PASS_PRIVATE_IGNORED=%s\n' "$path"
      private_pass=$((private_pass+1))
    else
      printf 'FAIL_PRIVATE_NOT_IGNORED=%s\n' "$path"
      failures=$((failures+1))
    fi
  done
  for path in "$name.pub" "nested/$name.pub"; do
    if git check-ignore -q "$path"; then
      printf 'FAIL_PUBLIC_IGNORED=%s\n' "$path"
      failures=$((failures+1))
    else
      printf 'PASS_PUBLIC_NOT_IGNORED=%s\n' "$path"
      public_pass=$((public_pass+1))
    fi
  done
done
printf 'PRIVATE_PASS=%s/8 PUBLIC_PASS=%s/8 FAILURES=%s\n' "$private_pass" "$public_pass" "$failures"
printf 'synthetic public certificate\n' > public-root-ca.pem
if git check-ignore -q public-root-ca.pem; then
  printf 'KNOWN_TRADEOFF_PUBLIC_PEM_IGNORED=public-root-ca.pem\n'
else
  printf 'PUBLIC_PEM_NOT_IGNORED=public-root-ca.pem\n'
fi
if [ "$failures" -ne 0 ]; then exit 1; fi
printf 'PASS_TOTAL=16/16\n'
