from __future__ import annotations
import os
import subprocess
import tempfile
from pathlib import Path

SOURCE_REPRODUCER_BLOB = "7d97d420c780318bb25c358242bd7d939cb152e5"
SOURCE_HELPER_BLOB = "4cd9473aedd25b2577fb3869e45054e106c1181c"
TARGET = "quant-local-model.service"

def system_unit_paths() -> list[str]:
    result = subprocess.run(["systemd-analyze", "unit-paths"], check=True, capture_output=True, text=True)
    return [line.strip() for line in result.stdout.splitlines() if line.strip().startswith("/")]

# Exact source-slice copy from PR #115 REPRODUCER.py / helper blob above.
def resolve_root_path(root: Path, candidate: Path) -> Path:
    root = root.absolute()
    candidate = candidate if candidate.is_absolute() else root / candidate
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"path outside fixture root: {candidate}") from exc
    pending = list(relative.parts)
    resolved: list[str] = []
    seen: set[tuple[str, int, int]] = set()
    hops = 0
    while pending:
        part = pending.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            if not resolved:
                raise ValueError("symlink escaped fixture root")
            resolved.pop()
            continue
        current = root.joinpath(*resolved, part)
        if current.is_symlink():
            st = current.lstat()
            identity = (str(current), st.st_dev, st.st_ino)
            if identity in seen:
                raise ValueError("symlink loop")
            seen.add(identity)
            hops += 1
            if hops > 40:
                raise ValueError("too many symlink hops")
            target = os.readlink(current)
            if os.path.isabs(target):
                if target == str(root) or target.startswith(str(root) + os.sep):
                    target_parts = list(Path(os.path.relpath(target, root)).parts)
                else:
                    target_parts = list(Path(target).parts[1:])
                resolved = []
            else:
                target_parts = list(Path(target).parts)
            pending = target_parts + pending
            continue
        resolved.append(part)
    return root.joinpath(*resolved)

def resolve_unit(root: Path, unit: str, paths: list[str]) -> Path | None:
    if not unit or "/" in unit or unit in (".", ".."):
        return None
    names = [unit]
    if "@" in unit and "." in unit:
        prefix, suffix = unit.rsplit("@", 1)
        if "." in suffix:
            unit_type = suffix.rsplit(".", 1)[1]
            names.append(f"{prefix}@.{unit_type}")
    for name in names:
        for unit_path in paths:
            candidate = root / unit_path.lstrip("/") / name
            if not (candidate.exists() or candidate.is_symlink()):
                continue
            try:
                resolved = resolve_root_path(root, candidate)
            except (OSError, ValueError):
                continue
            if resolved.is_file():
                return resolved
    return None

def unit_alias_names(root: Path, unit: str, paths: list[str]) -> list[str] | None:
    root = root.absolute()
    candidate = None
    for unit_path in paths:
        path = root / unit_path.lstrip("/") / unit
        if path.exists() or path.is_symlink():
            candidate = path
            break
    if candidate is None:
        return None
    names = [unit]
    current = candidate
    seen: set[tuple[str, int, int]] = set()
    hops = 0
    while current.is_symlink():
        try:
            st = current.lstat()
            identity = (str(current), st.st_dev, st.st_ino)
            if identity in seen:
                return None
            seen.add(identity)
            hops += 1
            if hops > 40:
                return None
            target = os.readlink(current)
        except OSError:
            return None
        if os.path.isabs(target):
            if target == str(root) or target.startswith(str(root) + os.sep):
                next_path = Path(target)
            else:
                next_path = root / target.lstrip("/")
        else:
            next_path = current.parent / target
        current = Path(os.path.normpath(next_path))
        try:
            current.relative_to(root)
        except ValueError:
            return None
        if current.name and current.name not in names:
            names.append(current.name)
    try:
        resolved = resolve_root_path(root, candidate)
    except (OSError, ValueError):
        return None
    if not resolved.is_file():
        return None
    if resolved.name not in names:
        names.append(resolved.name)
    return names

def guard_template_branch(root: Path, unit: str, paths: list[str]) -> bool:
    # Exact fail-closed branch from PR #115 reaches_target():
    # alias_names = unit_alias_names(root, unit, paths)
    # if alias_names is None: return True
    return unit_alias_names(root, unit, paths) is None

paths = system_unit_paths()
with tempfile.TemporaryDirectory(prefix="transverse-template-instance-") as td:
    root = Path(td)
    unit_dir = root / "usr/lib/systemd/system"
    unit_dir.mkdir(parents=True)
    (root / "etc/systemd/system").mkdir(parents=True)
    (unit_dir / "multi-user.target").write_text("[Unit]\nDescription=synthetic target\n")
    (unit_dir / "jarvis-oracle.service").write_text(
        "[Unit]\nDescription=synthetic JARVIS\n[Install]\nWantedBy=multi-user.target\nAlso=telemetry@blue.service\n"
    )
    (unit_dir / "telemetry@.service").write_text(
        "[Unit]\nDescription=synthetic template instance\n[Install]\nWantedBy=multi-user.target\n"
    )
    (unit_dir / TARGET).write_text(
        "[Unit]\nDescription=synthetic protected dependency\n[Install]\nWantedBy=multi-user.target\n"
    )
    resolved = resolve_unit(root, "telemetry@blue.service", paths)
    aliases = unit_alias_names(root, "telemetry@blue.service", paths)
    guard = guard_template_branch(root, "telemetry@blue.service", paths)
    proc = subprocess.run(
        ["systemctl", f"--root={root}", "enable", "jarvis-oracle.service"],
        capture_output=True, text=True,
    )
    template_link = (root / "etc/systemd/system/multi-user.target.wants/telemetry@blue.service").is_symlink()
    quant_link = (root / f"etc/systemd/system/multi-user.target.wants/{TARGET}").is_symlink()
    print("SYSTEMD_VERSION=" + subprocess.run(["systemd-analyze", "--version"], check=True, capture_output=True, text=True).stdout.splitlines()[0])
    print("SOURCE_REPRODUCER_BLOB=" + SOURCE_REPRODUCER_BLOB)
    print("SOURCE_HELPER_BLOB=" + SOURCE_HELPER_BLOB)
    print("RESOLVE_UNIT_TEMPLATE_FALLBACK=" + (str(resolved.relative_to(root)) if resolved else "NONE"))
    print("UNIT_ALIAS_NAMES=" + repr(aliases))
    print("GUARD_FAILS_CLOSED=" + str(guard))
    print("SYSTEMCTL_EXIT=" + str(proc.returncode))
    print("TEMPLATE_INSTANCE_LINK=" + str(template_link))
    print("QUANT_PULL_IN_LINK=" + str(quant_link))
    assert resolved is not None and resolved.name == "telemetry@.service"
    assert aliases is None and guard is True
    assert proc.returncode == 0 and template_link and not quant_link
    print("RESULT=PASS_TEMPLATE_INSTANCE_FALSE_POSITIVE_REPRODUCED")
