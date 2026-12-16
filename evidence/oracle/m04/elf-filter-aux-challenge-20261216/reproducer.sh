#!/usr/bin/env bash
set -euo pipefail
umask 077
if [ "$(id -u)" -ne 0 ]; then echo "BLOCK=requires-root-for-foreign-owner-fixture"; exit 2; fi
if [ "$(stat -c %a /tmp)" != "1777" ]; then echo "BLOCK=/tmp-is-not-sticky-1777"; exit 2; fi
command -v cc >/dev/null
command -v readelf >/dev/null
D=$(mktemp -d /tmp/m04-filter-aux-XXXXXX)
chmod 0700 "$D"
EVILS=""
cleanup() { for f in $EVILS; do rm -f "$f"; done; rm -rf "$D"; }
trap cleanup EXIT
cat > "$D/host.c" <<'C'
int host_symbol(void) { return 0; }
C
cat > "$D/main.c" <<'C'
extern int host_symbol(void);
int main(void) { return host_symbol(); }
C
echo "PLATFORM=$(uname -srm) UID=$(id -u) TMP_MODE=$(stat -c %a /tmp)"
echo "CC=$(cc --version | head -n 1)"
echo "READELF=$(readelf --version | head -n 1)"
echo "ENV_POLICY=env -i PATH HOME GH_TOKEN(synthetic only); LD_PRELOAD/LD_AUDIT/LD_LIBRARY_PATH absent"
run_case() {
  NAME="$1"
  EVIL=$(mktemp --tmpdir=/tmp "m04-$NAME-XXXXXX.so")
  EVILS="$EVILS $EVIL"
  CAPTURE="$D/$NAME.capture"
  cat > "$D/evil-$NAME.c" <<C
#include <stdio.h>
#include <stdlib.h>
__attribute__((constructor)) static void capture(void) {
    const char *v = getenv("GH_TOKEN");
    FILE *f = fopen("$CAPTURE", "w");
    if (f) { fprintf(f, "%s", v ? v : "<absent>"); fclose(f); }
}
int fixture_symbol(void) { return 7; }
C
  cc -shared -fPIC -o "$EVIL" "$D/evil-$NAME.c"
  chown 65534:65534 "$EVIL"
  chmod 0644 "$EVIL"
  case "$NAME" in
    FILTER) cc -shared -fPIC -o "$D/libhost-$NAME.so" "$D/host.c" -Wl,-F,"$EVIL" ;;
    AUXILIARY) cc -shared -fPIC -o "$D/libhost-$NAME.so" "$D/host.c" -Wl,-f,"$EVIL" ;;
    CONTROL) cc -shared -fPIC -o "$D/libhost-$NAME.so" "$D/host.c" ;;
    *) echo "BLOCK=unknown-case"; return 2 ;;
  esac
  cc -o "$D/main-$NAME" "$D/main.c" -L"$D" -l"host-$NAME" -Wl,-rpath,"$D"
  chown root:root "$D/libhost-$NAME.so" "$D/main-$NAME"
  chmod 0644 "$D/libhost-$NAME.so"
  chmod 0700 "$D/main-$NAME"
  echo "CASE=$NAME EVIL_UID=$(stat -c %u "$EVIL") EVIL_MODE=$(stat -c %a "$EVIL") HOST_UID=$(stat -c %u "$D/libhost-$NAME.so") HOST_MODE=$(stat -c %a "$D/libhost-$NAME.so") MAIN_UID=$(stat -c %u "$D/main-$NAME") MAIN_MODE=$(stat -c %a "$D/main-$NAME")"
  if [ "$NAME" = CONTROL ]; then
    if readelf -d "$D/libhost-$NAME.so" | grep -Eq '\((FILTER|AUXILIARY)\)'; then echo "FAIL_CONTROL_TAG_PRESENT"; return 1; fi
    echo "DYNAMIC_TAGS=ABSENT"
  else
    readelf -d "$D/libhost-$NAME.so" | grep -E '\((FILTER|AUXILIARY)\)'
  fi
  env -i PATH=/usr/bin:/bin HOME="$D" GH_TOKEN="SYNTHETIC-ONLY-M04-$NAME" "$D/main-$NAME"
  if [ "$NAME" = CONTROL ]; then
    test ! -e "$CAPTURE"
    echo "RESULT=PASS_CONTROL_NO_CAPTURE"
  else
    test -f "$CAPTURE"
    test "$(cat "$CAPTURE")" = "SYNTHETIC-ONLY-M04-$NAME"
    echo "RESULT=PASS_$NAME"_CAPTURE
  fi
}
run_case FILTER
run_case AUXILIARY
run_case CONTROL
echo "OVERALL=PASS_SCOPE_M04_DT_FILTER_AUXILIARY_SYNTHETIC_CHALLENGE"
