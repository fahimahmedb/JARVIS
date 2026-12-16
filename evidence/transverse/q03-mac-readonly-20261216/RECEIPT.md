# Receipt — Q03 Mac read-only probe

## Scope and identity

- Role: Ingénieur transverse.
- Date: 2026-12-16.
- Support branch: `support/transverse-q03-mac-readonly-20261216`.
- Exact base: `main@f3f8aaa1a18ccf3ba9223aee825e87132dafcdc5`.
- Scope: Q03 only — bounded read-only host identity and tool-path probe on the already registered Mac device.
- No source/product code, personal file, configuration, account, permission, service, runtime, Oracle or Quant-Trade state was modified.

## Preflight actually observed

- `list_devices`: `MacBook-Air.lan` ONLINE, device `a49046cc-94c2-4f5c-81a1-95d0fef7d4f3`; `quant-p0-targer` OFFLINE, last seen 6 h earlier.
- `list_sessions` on Mac before the probe: `No active sessions`.
- `list_remote_tool_calls`: no retained background calls.
- No prior process or shared operation was stopped or altered.

## Command actually executed

Shell: `zsh`

```sh
set +e
printf 'UNAME='; uname -s
printf 'UID='; id -u
printf 'HOST='; hostname
for x in ssh git python3 gh oci; do printf '%s=' "$x"; command -v "$x" || true; done
printf 'PROBE_EXIT=%s\\n' "$?"
```

## Raw output returned by the remote process

```text
UNAME=Darwin
UID=501
HOST=MacBook-Air.lan
ssh=/usr/bin/ssh
git=/usr/bin/git
python3=/usr/local/bin/python3
gh=/usr/local/bin/gh
oci=PROBE_EXIT=0
```

- PID: `97341`.
- Process state: finished normally.
- Exit: `0`.
- Measured duration: `59 ms`.
- No active session was used or left running by this probe.

## Verdict

`PASS_SCOPE_Q03_MAC_READ_ONLY_PROBE`.

This establishes only that, at this observation, the registered Mac was reachable, identified itself as Darwin / UID 501, and exposed the listed executable paths. The empty `command -v oci` result means only that no OCI CLI path was returned in this shell's PATH; it does not establish whether an OCI API or console is accessible.

## Explicit limits

- Q04 (SSH Oracle): `UNKNOWN`; no remote SSH attempt was made, and no admitted destination/profile was established by this probe.
- Q05 (OCI): `UNKNOWN`; no API, console, quota, volume, attachment or billing query was made.
- ARM device `quant-p0-targer` remained OFFLINE; no reconnect attempt was made.
- No inference about Oracle host state, Linux runtime, UID 994, active services, Quant-Trade or another chat's activity.
- No permission or admission is conferred by this receipt.
