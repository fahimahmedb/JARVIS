#!/usr/bin/env bash
set -euo pipefail

candidate_ignore=${1:?usage: test_gitignore_modern_ssh_names.sh PATH_TO_CANDIDATE_GITIGNORE}
[[ -f "$candidate_ignore" ]]
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

mkdir -p "$work/baseline" "$work/candidate"
cat > "$work/baseline/.gitignore" <<'BASELINE'
__pycache__/
*.pyc
var/

# Local environment and credential material; .env.example is safe to commit.
.env
.env.*
!.env.example
*.key
*.pem
*.p12
*.pfx
id_rsa
id_ed25519
id_ecdsa
id_dsa
id_ed25519_sk
id_ecdsa_sk
BASELINE
cp "$candidate_ignore" "$work/candidate/.gitignore"

names=(id_ecdsa id_ecdsa384_sk id_ecdsa_sk id_ed25519 id_ed25519_sk id_mldsa44_ed25519 id_mldsa87_p384 id_rsa)
run_case() {
  local label=$1 rules_file=$2 expected_private=$3 repo="$work/$1-repo"
  local private_pass=0 public_pass=0 failures=0 total=$(( ${#names[@]} * 2 ))
  mkdir -p "$repo/nested"
  git -C "$repo" init -q
  cp "$rules_file" "$repo/.gitignore"
  for name in "${names[@]}"; do
    printf 'synthetic-only private fixture\n' > "$repo/$name"
    printf 'synthetic-only private fixture\n' > "$repo/nested/$name"
    printf 'synthetic-only public fixture\n' > "$repo/$name.pub"
    printf 'synthetic-only public fixture\n' > "$repo/nested/$name.pub"
  done
  for name in "${names[@]}"; do
    for path in "$name" "nested/$name"; do
      if git -C "$repo" check-ignore -q "$path"; then
        private_pass=$((private_pass+1))
      else
        failures=$((failures+1))
      fi
    done
    for path in "$name.pub" "nested/$name.pub"; do
      if git -C "$repo" check-ignore -q "$path"; then
        failures=$((failures+1))
      else
        public_pass=$((public_pass+1))
      fi
    done
  done
  printf '%s_PRIVATE_IGNORED=%s/%s\n' "$label" "$private_pass" "$total"
  printf '%s_PUBLIC_NOT_IGNORED=%s/%s\n' "$label" "$public_pass" "$total"
  printf '%s_FAILURES=%s\n' "$label" "$failures"
  if [[ "$private_pass" -ne "$expected_private" || "$public_pass" -ne "$total" || "$failures" -ne $((total-expected_private)) ]]; then
    printf 'FAIL_%s_ASSERTION\n' "$label" >&2
    return 1
  fi
}

run_case RED "$work/baseline/.gitignore" 10
run_case GREEN "$work/candidate/.gitignore" 16
printf 'PASS_TOTAL=64/64_EXPECTED\n'
