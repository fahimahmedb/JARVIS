from __future__ import annotations
import os
import re
import subprocess
import tempfile
from collections import deque
from pathlib import Path

TARGET = "quant-local-model.service"

def system_unit_paths() -> list[str]:
    result = subprocess.run(
        ["systemd-analyze", "unit-paths"],
        check=True,
        capture_output=True,
        text=True,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip().startswith("/")]

def resolve_root_path(root: Path, candidate: Path) -> Path:
    """Exact source fragment from PR #114 helper blob 721027fdc9f81e75dcc0ea79833cd758163cc41b."""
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

def unit_dropins(root: Path, unit: str, paths: list[str]) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for unit_path in paths:
        candidate = root / unit_path.lstrip("/") / f"{unit}.d"
        # systemd does not load a symlinked unit.d directory.
        # Symlinked .conf files inside a real directory are still resolved below.
        if candidate.is_symlink() or not candidate.is_dir():
            continue
        try:
            directory = resolve_root_path(root, candidate)
        except (OSError, ValueError):
            continue
        if not directory.is_dir():
            continue
        try:
            entries = sorted(directory.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for entry in entries:
            if not entry.name.endswith(".conf"):
                continue
            try:
                resolved = resolve_root_path(root, entry)
            except (OSError, ValueError):
                continue
            if resolved.is_file() and resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
    return found

def install_also_values(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return []
    section = ""
    logical = ""
    continued = False
    values: list[str] = []
    def inspect(line: str) -> None:
        if section != "Install":
            return
        match = re.match(r"^[ \t]*Also[ \t]*=[ \t]*(.*)$", line)
        if match:
            values.extend(token for token in match.group(1).split() if token)
    for raw in lines:
        if re.match(r"^[ \t]*[#;]", raw):
            continue
        logical = f"{logical} {raw}" if continued else raw
        if re.search(r"\\[ \t]*$", logical):
            logical = re.sub(r"\\[ \t]*$", "", logical)
            continued = True
            continue
        continued = False
        section_match = re.match(r"^[ \t]*\[([^]]+)\][ \t]*$", logical)
        if section_match:
            section = section_match.group(1)
            logical = ""
            continue
        inspect(logical)
        logical = ""
    if continued:
        inspect(logical)
    return values

def expand_install_also_token(token: str, current_unit: str) -> str | None:
    if "%" not in token:
        return token
    stem = current_unit.rsplit(".", 1)[0]
    if "@" in stem:
        prefix, instance = stem.split("@", 1)
    else:
        prefix, instance = stem, ""
    replacements = {"%n": current_unit, "%i": instance, "%p": prefix, "%j": prefix.rsplit("-", 1)[-1]}
    expanded = token
    for specifier, value in replacements.items():
        expanded = expanded.replace(specifier, value)
    return None if "%" in expanded else expanded

def reaches_target(root: Path, start_unit: str, target_unit: str = TARGET) -> bool:
    paths = system_unit_paths()
    target_path = resolve_unit(root, target_unit, paths)
    queue: deque[str] = deque([start_unit])
    visited: set[Path] = set()
    while queue:
        unit = queue.popleft()
        if unit == target_unit:
            return True
        resolved = resolve_unit(root, unit, paths)
        if resolved is None:
            continue
        if target_path is not None and resolved == target_path:
            return True
        if resolved in visited:
            continue
        visited.add(resolved)
        files = [resolved]
        alias_names = unit_alias_names(root, unit, paths)
        if alias_names is None:
            return True
        for dropin_name in set(alias_names) | {unit, resolved.name}:
            files.extend(unit_dropins(root, dropin_name, paths))
        for source in files:
            for raw_next_unit in install_also_values(source):
                next_unit = expand_install_also_token(raw_next_unit, unit)
                if next_unit is None:
                    return True
                if next_unit == target_unit:
                    return True
                next_path = resolve_unit(root, next_unit, paths)
                if next_path is not None and target_path is not None and next_path == target_path:
                    return True
                if next_path is not None:
                    queue.append(next_unit)
    return False

def fixture(root: Path, dropin_name: str, also_value: str) -> None:
    unit_dir = root / "usr/lib/systemd/system"
    (unit_dir / f"{dropin_name}.service.d").mkdir(parents=True, exist_ok=True)
    (root / "etc/systemd/system").mkdir(parents=True, exist_ok=True)
    (unit_dir / "multi-user.target").write_text("[Unit]\nDescription=synthetic target\n")
    (unit_dir / "jarvis-oracle.service").write_text("[Unit]\nDescription=synthetic JARVIS\n[Install]\nWantedBy=multi-user.target\nAlso=alias-one.service\n")
    (unit_dir / "telemetry.service").write_text("[Unit]\nDescription=synthetic alias target\n[Install]\nWantedBy=multi-user.target\n")
    (unit_dir / "quant-local-model.service").write_text("[Unit]\nDescription=synthetic protected dependency\n[Install]\nWantedBy=multi-user.target\n")
    (unit_dir / "alias-one.service").symlink_to("alias-two.service")
    (unit_dir / "alias-two.service").symlink_to("/usr/lib/systemd/system/telemetry.service")
    (unit_dir / f"{dropin_name}.service.d/10-install.conf").write_text(f"[Install]\nAlso={also_value}\n")

def run_case(name: str, dropin_name: str, also_value: str) -> tuple[bool, bool]:
    with tempfile.TemporaryDirectory(prefix=f"m01-alias-{name}-") as td:
        root=Path(td)
        fixture(root,dropin_name,also_value)
        guard=reaches_target(root,"jarvis-oracle.service")
        subprocess.run(["systemctl",f"--root={root}","enable","jarvis-oracle.service"],check=True,capture_output=True,text=True)
        pulled=(root/"etc/systemd/system/multi-user.target.wants/quant-local-model.service").is_symlink()
        return guard,pulled

def run_symlinked_dropin_directory_case() -> tuple[bool, bool]:
    with tempfile.TemporaryDirectory(prefix="m01-symlinked-dropin-dir-") as td:
        root = Path(td)
        unit_dir = root / "usr/lib/systemd/system"
        unit_dir.mkdir(parents=True, exist_ok=True)
        (root / "etc/systemd/system").mkdir(parents=True, exist_ok=True)
        (unit_dir / "multi-user.target").write_text("[Unit]\nDescription=synthetic target\n")
        (unit_dir / "jarvis-oracle.service").write_text("[Unit]\nDescription=synthetic JARVIS\n[Install]\nWantedBy=multi-user.target\nAlso=alias-one.service\n")
        (unit_dir / "telemetry.service").write_text("[Unit]\nDescription=synthetic alias target\n[Install]\nWantedBy=multi-user.target\n")
        (unit_dir / "quant-local-model.service").write_text("[Unit]\nDescription=synthetic protected dependency\n[Install]\nWantedBy=multi-user.target\n")
        (unit_dir / "alias-one.service").symlink_to("alias-two.service")
        (unit_dir / "alias-two.service").symlink_to("/usr/lib/systemd/system/telemetry.service")
        outside_dropins = root / "usr/share/jarvis/alias-two.service.d"
        outside_dropins.mkdir(parents=True, exist_ok=True)
        (outside_dropins / "10-install.conf").write_text("[Install]\nAlso=quant-local-model.service\n")
        (unit_dir / "alias-two.service.d").symlink_to("/usr/share/jarvis/alias-two.service.d")
        root_etc = root / "etc/systemd/system/jarvis-oracle.service.d"
        root_etc.mkdir(parents=True, exist_ok=True)
        (root_etc / "10-install.conf").write_text("[Install]\nWantedBy=multi-user.target\nAlso=alias-one.service\n")
        guard = reaches_target(root, "jarvis-oracle.service")
        subprocess.run(["systemctl", f"--root={root}", "enable", "jarvis-oracle.service"], check=True, capture_output=True, text=True)
        pulled = (root / "etc/systemd/system/multi-user.target.wants/quant-local-model.service").is_symlink()
        return guard, pulled


if __name__ == "__main__":
    print("SYSTEMD_VERSION="+subprocess.run(["systemd-analyze","--version"],check=True,capture_output=True,text=True).stdout.splitlines()[0])
    guard,pulled=run_case("intermediate-alias","alias-two","quant-local-model.service")
    print(f"INTERMEDIATE_ALIAS_DROPIN_GUARD={guard}")
    print(f"SYSTEMCTL_ROOT_ENABLE_PULLED_QUANT={pulled}")
    guard2,pulled2=run_case("direct-alias","alias-one","quant-local-model.service")
    print(f"DIRECT_ALIAS_DROPIN_GUARD={guard2}")
    print(f"DIRECT_ALIAS_SYSTEMCTL_ROOT_ENABLE_PULLED_QUANT={pulled2}")
    guard3,pulled3=run_case("unrelated","alias-two","telemetry.service")
    print(f"UNRELATED_INTERMEDIATE_DROPIN_GUARD={guard3}")
    print(f"UNRELATED_SYSTEMCTL_ROOT_ENABLE_PULLED_QUANT={pulled3}")
    guard4,pulled4=run_symlinked_dropin_directory_case()
    print(f"SYMLINKED_DROPIN_DIRECTORY_GUARD={guard4}")
    print(f"SYMLINKED_DROPIN_DIRECTORY_SYSTEMCTL_ROOT_ENABLE_PULLED_QUANT={pulled4}")
