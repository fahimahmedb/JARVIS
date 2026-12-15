#!/usr/bin/env bash
set -euo pipefail

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
git init -q

# Counterexample: a file tracked before ignore rules remains tracked.
printf 'synthetic-only\n' > already-tracked.pem
git add already-tracked.pem
git -c user.name='JARVIS test' -c user.email='jarvis-test@example.invalid' commit -qm 'fixture: tracked file counterexample'

cat > .gitignore <<'IGNORE'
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
IGNORE

mkdir -p nested
for f in .env .env.local .env.production nested/.env nested/.env.staging id_rsa id_ed25519 tls.key signing.pem bundle.p12 bundle.pfx; do
  mkdir -p "$(dirname "$f")"
  printf 'synthetic-only\n' > "$f"
done
printf 'example\n' > .env.example
printf 'example\n' > nested/.env.example

ignored=$(git check-ignore -v .env .env.local .env.production nested/.env nested/.env.staging id_rsa id_ed25519 tls.key signing.pem bundle.p12 bundle.pfx)
if git check-ignore .env.example nested/.env.example >/dev/null 2>&1; then
  echo 'FAIL: example unexpectedly ignored'
  exit 1
fi
tracked=$(git ls-files --error-unmatch already-tracked.pem)
if [ "$tracked" != 'already-tracked.pem' ]; then
  echo 'FAIL: tracked-file counterexample'
  exit 1
fi

printf 'IGNORED_COUNT=%s\n' "$(printf '%s\n' "$ignored" | wc -l | tr -d ' ')"
printf 'EXAMPLE_NOT_IGNORED=PASS\nTRACKED_FILE_STILL_TRACKED=PASS\n'
printf '%s\n' "$ignored"
