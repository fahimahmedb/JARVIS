#!/usr/bin/env bash
set -euo pipefail

command -v systemctl >/dev/null
version=$(systemctl --version | head -n 1)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

make_root() {
  local root=$1 include_also=$2
  mkdir -p "$root/etc/systemd/system" "$root/usr/lib/systemd/system"
  cat > "$root/usr/lib/systemd/system/multi-user.target" <<'UNIT'
[Unit]
Description=Synthetic multi-user target
UNIT
  if [ "$include_also" = yes ]; then
    cat > "$root/usr/lib/systemd/system/jarvis-oracle.service" <<'UNIT'
[Unit]
Description=Synthetic JARVIS service
[Install]
WantedBy=multi-user.target
Also=quant-local-model.service
UNIT
  else
    cat > "$root/usr/lib/systemd/system/jarvis-oracle.service" <<'UNIT'
[Unit]
Description=Synthetic JARVIS service
[Install]
WantedBy=multi-user.target
UNIT
  fi
  cat > "$root/usr/lib/systemd/system/quant-local-model.service" <<'UNIT'
[Unit]
Description=Synthetic Quant model service
[Install]
WantedBy=multi-user.target
UNIT
}

without="$work/without-also"
with="$work/with-also"
make_root "$without" no
make_root "$with" yes
systemctl --root="$without" enable jarvis-oracle.service >"$work/without-also.log" 2>&1
systemctl --root="$with" enable jarvis-oracle.service >"$work/with-also.log" 2>&1

without_links=$(find "$without/etc/systemd/system" -type l -printf '%P\n' | sort)
with_links=$(find "$with/etc/systemd/system" -type l -printf '%P\n' | sort)
expected_without='multi-user.target.wants/jarvis-oracle.service'
expected_with=$'multi-user.target.wants/jarvis-oracle.service\nmulti-user.target.wants/quant-local-model.service'
[ "$without_links" = "$expected_without" ]
[ "$with_links" = "$expected_with" ]
[ "$(readlink "$with/etc/systemd/system/multi-user.target.wants/quant-local-model.service")" = '/usr/lib/systemd/system/quant-local-model.service' ]
printf 'SYSTEMD_VERSION=%s\n' "$version"
printf 'WITHOUT_ALSO_LINKS=%s\n' "$(printf '%s' "$without_links" | tr '\n' ',')"
printf 'WITH_ALSO_LINKS=%s\n' "$(printf '%s' "$with_links" | tr '\n' ',')"
printf 'PASS_NO_ALSO_CONTROL=1/1\nPASS_ALSO_ENABLES_QUANT=1/1\nPASS_TEMP_ROOT_SYMLINK_TARGET=1/1\n'
printf 'SCOPE=systemctl --root temporary trees only; no start/stop/daemon-reload on live host\n'
