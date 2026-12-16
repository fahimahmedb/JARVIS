#!/usr/bin/env bash
set -euo pipefail
if [[ "$(id -u)" != "0" ]]; then
  echo "BLOCK_ROOT_REQUIRED_FOR_FOREIGN_OWNER_FIXTURE"
  exit 77
fi
work=$(mktemp -d /tmp/jarvis-m04-dtaudit.XXXXXX)
trap 'rm -rf "$work"' EXIT
chmod 0700 "$work"
mkdir -m 0700 "$work/home" "$work/home/gh"
cat > "$work/audit.c.in" <<'C'
#define _GNU_SOURCE
#include <link.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#define MARKER "@MARKER@"
unsigned int la_version(unsigned int version) {
    const char *token = getenv("GH_TOKEN");
    if (token) {
        int fd = open(MARKER, O_WRONLY | O_CREAT | O_TRUNC, 0600);
        if (fd >= 0) { (void)write(fd, token, strlen(token)); (void)close(fd); }
    }
    return LAV_CURRENT;
}
unsigned int la_objopen(struct link_map *map, Lmid_t lmid, uintptr_t *cookie) {
    return LA_FLG_BINDTO | LA_FLG_BINDFROM;
}
C
sed "s|@MARKER@|$work/captured|g" "$work/audit.c.in" > "$work/audit.c"
cat > "$work/main.c" <<'C'
int main(void) { return 0; }
C
{
  echo "WORK=$work"
  echo "UID=$(id -u)"
  echo "ARCH=$(uname -m)"
  echo "CC=$(cc --version | head -1)"
  echo "LD=$(ld --version | head -1)"
  echo "READELF=$(readelf --version | head -1)"
  cc -fPIC -shared -o "$work/audit.so" "$work/audit.c"
  chown 65534:65534 "$work/audit.so"
  chmod 0644 "$work/audit.so"
  cc -o "$work/target-audit" "$work/main.c" -Wl,--audit="$work/audit.so"
  cc -o "$work/target-depaudit" "$work/main.c" -Wl,--depaudit="$work/audit.so"
  cc -o "$work/target-control" "$work/main.c"
  for f in target-audit target-depaudit target-control; do chown 0:0 "$work/$f"; chmod 0700 "$work/$f"; done
  echo "--- FILE METADATA ---"
  stat -c '%n uid=%u gid=%g mode=%a type=%F' "$work/target-audit" "$work/target-depaudit" "$work/target-control" "$work/audit.so"
  echo "--- DT_AUDIT ---"
  readelf -d "$work/target-audit" | grep -E '\(AUDIT\)|\(NEEDED\)|\(RPATH\)|\(RUNPATH\)'
  rm -f "$work/captured"
  env -i PATH=/usr/bin:/bin HOME="$work/home" GH_CONFIG_DIR="$work/home/gh" GH_TOKEN=SYNTHETIC-ONLY-M04-DT-AUDIT "$work/target-audit"
  test "$(cat "$work/captured")" = "SYNTHETIC-ONLY-M04-DT-AUDIT"
  echo "PASS_DT_AUDIT_CAPTURE"
  echo "--- DT_DEPAUDIT ---"
  readelf -d "$work/target-depaudit" | grep -E '\(DEPAUDIT\)|\(NEEDED\)|\(RPATH\)|\(RUNPATH\)'
  rm -f "$work/captured"
  env -i PATH=/usr/bin:/bin HOME="$work/home" GH_CONFIG_DIR="$work/home/gh" GH_TOKEN=SYNTHETIC-ONLY-M04-DT-DEPAUDIT "$work/target-depaudit"
  test "$(cat "$work/captured")" = "SYNTHETIC-ONLY-M04-DT-DEPAUDIT"
  echo "PASS_DT_DEPAUDIT_CAPTURE"
  echo "--- NEGATIVE CONTROL ---"
  if readelf -d "$work/target-control" | grep -E '\(AUDIT\)|\(DEPAUDIT\)'; then
    echo "FAIL_CONTROL_UNEXPECTED_AUDIT_TAG"
    exit 12
  fi
  rm -f "$work/captured"
  env -i PATH=/usr/bin:/bin HOME="$work/home" GH_CONFIG_DIR="$work/home/gh" GH_TOKEN=SYNTHETIC-ONLY-M04-CONTROL "$work/target-control"
  test ! -e "$work/captured"
  echo "PASS_CONTROL_NO_CAPTURE"
  echo "--- ENVIRONMENT ---"
  echo "CHILD_ENV=env -i PATH HOME GH_CONFIG_DIR GH_TOKEN; LD_PRELOAD/LD_AUDIT/LD_LIBRARY_PATH absent"
  echo "RESULT=PASS_SCOPE_M04_DTAUDIT_DEPAUDIT_SYNTHETIC_CHALLENGE"
  echo "--- GENERATED ARTIFACT SHA256 ---"
  sha256sum "$work/audit.c" "$work/audit.so" "$work/main.c" "$work/target-audit" "$work/target-depaudit" "$work/target-control"
} 2>&1
