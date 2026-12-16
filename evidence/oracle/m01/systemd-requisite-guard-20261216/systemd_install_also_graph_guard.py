#!/usr/bin/env python3
"""Fixture-only checker for transitive systemd [Install] Also activation paths."""
from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path
from unittest.mock import patch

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
    """Resolve symlinks with absolute targets interpreted inside systemctl --root."""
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
                    # systemctl --root interprets an absolute unit symlink target
                    # as absolute inside the supplied root, not the host root.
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
            try:
                candidate.lstat()
            except FileNotFoundError:
                continue
            resolved = resolve_root_path(root, candidate)
            try:
                info = resolved.stat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode):
                return resolved
    return None


def unit_alias_names(root: Path, unit: str, paths: list[str]) -> list[str] | None:
    """Return every unit filename in a symlink alias chain; None means fail closed."""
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
        try:
            candidate_info = candidate.lstat()
        except FileNotFoundError:
            continue
        # systemd does not load a symlinked unit.d directory.
        # Symlinked .conf files inside a real directory are still resolved below.
        if stat.S_ISLNK(candidate_info.st_mode):
            continue
        directory = resolve_root_path(root, candidate)
        try:
            dir_info = directory.stat()
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(dir_info.st_mode):
            continue
        # Permission and traversal errors must propagate; silently skipping a
        # drop-in directory can hide an effective systemd [Install] Also edge.
        entries = sorted(directory.iterdir(), key=lambda p: p.name)
        for entry in entries:
            if not entry.name.endswith(".conf"):
                continue
            resolved = resolve_root_path(root, entry)
            try:
                file_info = resolved.stat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(file_info.st_mode) and resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
    return found


def install_also_values(path: Path) -> list[str]:
    # An unreadable or undecodable unit/drop-in is UNKNOWN, never an empty
    # dependency list. Let the caller fail closed.
    lines = path.read_text(encoding="utf-8").splitlines()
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
    """Expand common unit-name specifiers; unknown dynamic forms fail closed."""
    if "%" not in token:
        return token
    stem = current_unit.rsplit(".", 1)[0]
    if "@" in stem:
        prefix, instance = stem.split("@", 1)
    else:
        prefix, instance = stem, ""
    replacements = {
        "%n": current_unit,
        "%i": instance,
        "%p": prefix,
        "%j": prefix.rsplit("-", 1)[-1],
    }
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
        # systemd may apply drop-ins to every alias name in the symlink chain.
        alias_names = unit_alias_names(root, unit, paths)
        if alias_names is None:
            # An incomplete or unsafe alias chain cannot be proven free of pull-ins.
            return True
        for dropin_name in set(alias_names) | {unit, resolved.name}:
            files.extend(unit_dropins(root, dropin_name, paths))
        for source in files:
            for raw_next_unit in install_also_values(source):
                next_unit = expand_install_also_token(raw_next_unit, unit)
                if next_unit is None:
                    # A specifier not modeled by this checker cannot be proven safe.
                    return True
                if next_unit == target_unit:
                    return True
                next_path = resolve_unit(root, next_unit, paths)
                if next_path is not None and target_path is not None and next_path == target_path:
                    return True
                if next_path is not None:
                    queue.append(next_unit)
    return False


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def make_base(root: Path, candidate: Path) -> None:
    write(root / "usr/lib/systemd/system/multi-user.target", "[Unit]\nDescription=synthetic target\n")
    write(root / "usr/lib/systemd/system/quant-local-model.service", "[Unit]\nDescription=synthetic Quant\n[Install]\nWantedBy=multi-user.target\n")
    write(root / "usr/lib/systemd/system/telemetry.service", "[Unit]\nDescription=synthetic telemetry\n[Install]\nWantedBy=multi-user.target\n")
    dest = root / "usr/lib/systemd/system/jarvis-oracle.service"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(candidate.read_bytes())


def semantic_enable(root: Path) -> bool:
    subprocess.run(
        ["systemctl", f"--root={root}", "enable", "jarvis-oracle.service"],
        check=True,
        capture_output=True,
        text=True,
    )
    return (root / "etc/systemd/system/multi-user.target.wants/quant-local-model.service").is_symlink()


def self_test(candidate: Path) -> int:
    cases = 0
    with tempfile.TemporaryDirectory(prefix="m01-systemd-also-graph-") as temp:
        base = Path(temp)

        # No implicit target path in the exact PR101 candidate alone.
        root = base / "candidate"
        make_base(root, candidate)
        assert not reaches_target(root, "jarvis-oracle.service")
        cases += 1
        print("CANDIDATE_WITHOUT_DROPINS_OR_ALIASES=PASS")

        # An unreadable drop-in directory or file is not equivalent to no
        # dependency. The check must return an error (exit 2), not a safe NO.
        for unreadable_kind in ("directory", "file"):
            root = base / f"unreadable-{unreadable_kind}"
            make_base(root, candidate)
            dropin = root / "usr/lib/systemd/system/jarvis-oracle.service.d/10-install.conf"
            write(dropin, "[Install]\\nAlso=quant-local-model.service\\n")
            if unreadable_kind == "directory":
                original_iterdir = Path.iterdir
                def deny_dropin_iterdir(path: Path):
                    if path.name == "jarvis-oracle.service.d":
                        raise PermissionError("synthetic unreadable drop-in directory")
                    return original_iterdir(path)
                with patch.object(Path, "iterdir", deny_dropin_iterdir):
                    status = main(["guard", "--check", str(root), "jarvis-oracle.service", TARGET])
            else:
                original_read_text = Path.read_text
                def deny_dropin_read(path: Path, *args, **kwargs):
                    if path.name == "10-install.conf":
                        raise PermissionError("synthetic unreadable drop-in file")
                    return original_read_text(path, *args, **kwargs)
                with patch.object(Path, "read_text", deny_dropin_read):
                    status = main(["guard", "--check", str(root), "jarvis-oracle.service", TARGET])
            assert status == 2, f"unreadable {unreadable_kind} was not fail-closed"
            cases += 1
            print(f"UNREADABLE_INSTALL_DROPIN_{unreadable_kind.upper()}_FAIL_CLOSED=PASS")

        # Every standard persistent/runtime unit search path can supply the Install section.
        for unit_path in (
            "/etc/systemd/system",
            "/run/systemd/system",
            "/usr/local/lib/systemd/system",
            "/usr/lib/systemd/system",
        ):
            name = unit_path.strip("/").replace("/", "_")
            root = base / f"dropin-{name}"
            make_base(root, candidate)
            write(root / unit_path.lstrip("/") / "jarvis-oracle.service.d/10-install.conf",
                  "[Install]\nWantedBy=multi-user.target\nAlso=quant-local-model.service\n")
            assert reaches_target(root, "jarvis-oracle.service")
            assert semantic_enable(root)
            cases += 1
            print(f"DROPIN_PATH_{unit_path}=PASS")

        # A symlinked drop-in outside the unit directories is followed by systemd.
        root = base / "dropin-symlink"
        make_base(root, candidate)
        write(root / "usr/share/jarvis/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=quant-local-model.service\n")
        link = root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf"
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to("../../../../usr/share/jarvis/10-install.conf")
        assert reaches_target(root, "jarvis-oracle.service")
        assert semantic_enable(root)
        cases += 1
        print("SYMLINKED_DROPIN_PULL_IN_AND_GUARD=PASS")

        # A symlinked .service.d directory is not loaded by systemd.
        root = base / "symlinked-dropin-directory"
        make_base(root, candidate)
        (root / "usr/lib/systemd/system/alias-one.service").symlink_to("alias-two.service")
        (root / "usr/lib/systemd/system/alias-two.service").symlink_to(
            "/usr/lib/systemd/system/telemetry.service"
        )
        write(root / "usr/share/jarvis/alias-two.service.d/10-install.conf",
              "[Install]\nAlso=quant-local-model.service\n")
        (root / "usr/lib/systemd/system/alias-two.service.d").symlink_to(
            "/usr/share/jarvis/alias-two.service.d"
        )
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=alias-one.service\n")
        assert not reaches_target(root, "jarvis-oracle.service")
        assert not semantic_enable(root)
        cases += 1
        print("SYMLINKED_DROPIN_DIRECTORY_NEGATIVE_CONTROL=PASS")


        # An alias symlink to the protected unit is equivalent to the target name.
        root = base / "alias"
        make_base(root, candidate)
        (root / "usr/lib/systemd/system/quant-model-alias-two.service").symlink_to(
            "/usr/lib/systemd/system/quant-local-model.service"
        )
        (root / "usr/lib/systemd/system/quant-model-alias-one.service").symlink_to(
            "quant-model-alias-two.service"
        )
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=quant-model-alias-one.service\n")
        assert reaches_target(root, "jarvis-oracle.service")
        assert semantic_enable(root)
        cases += 1
        print("ALIAS_SYMLINK_PULL_IN_AND_GUARD=PASS")

        # A drop-in on the directly referenced alias is included.
        root = base / "direct-alias-dropin"
        make_base(root, candidate)
        (root / "usr/lib/systemd/system/alias-one.service").symlink_to("telemetry.service")
        write(root / "usr/lib/systemd/system/alias-one.service.d/10-install.conf",
              "[Install]\nAlso=quant-local-model.service\n")
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=alias-one.service\n")
        assert reaches_target(root, "jarvis-oracle.service")
        assert semantic_enable(root)
        cases += 1
        print("DIRECT_ALIAS_DROPIN_PULL_IN_AND_GUARD=PASS")

        # A drop-in on an intermediate alias must also be included.
        root = base / "intermediate-alias-dropin"
        make_base(root, candidate)
        (root / "usr/lib/systemd/system/alias-one.service").symlink_to("alias-two.service")
        (root / "usr/lib/systemd/system/alias-two.service").symlink_to(
            "/usr/lib/systemd/system/telemetry.service"
        )
        write(root / "usr/lib/systemd/system/alias-two.service.d/10-install.conf",
              "[Install]\nAlso=quant-local-model.service\n")
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=alias-one.service\n")
        assert reaches_target(root, "jarvis-oracle.service")
        assert semantic_enable(root)
        cases += 1
        print("INTERMEDIATE_ALIAS_DROPIN_PULL_IN_AND_GUARD=PASS")

        # An unrelated intermediate-alias drop-in remains a negative control.
        root = base / "intermediate-alias-unrelated"
        make_base(root, candidate)
        (root / "usr/lib/systemd/system/alias-one.service").symlink_to("alias-two.service")
        (root / "usr/lib/systemd/system/alias-two.service").symlink_to(
            "/usr/lib/systemd/system/telemetry.service"
        )
        write(root / "usr/lib/systemd/system/alias-two.service.d/10-install.conf",
              "[Install]\nAlso=telemetry.service\n")
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=alias-one.service\n")
        assert not reaches_target(root, "jarvis-oracle.service")
        assert not semantic_enable(root)
        cases += 1
        print("INTERMEDIATE_ALIAS_UNRELATED_CONTROL=PASS")

        # Also can pull in the protected unit transitively through another unit.
        root = base / "transitive"
        make_base(root, candidate)
        write(root / "usr/lib/systemd/system/helper.service",
              "[Unit]\nDescription=helper\n[Install]\nWantedBy=multi-user.target\nAlso=quant-local-model.service\n")
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=helper.service\n")
        assert reaches_target(root, "jarvis-oracle.service")
        assert semantic_enable(root)
        cases += 1
        print("TRANSITIVE_ALSO_PULL_IN_AND_GUARD=PASS")

        # systemd expands %i in the Install section of a referenced template instance.
        root = base / "specifier"
        make_base(root, candidate)
        write(root / "usr/lib/systemd/system/helper@.service",
              "[Unit]\nDescription=helper template\n[Install]\nWantedBy=multi-user.target\nAlso=quant-%i.service\n")
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=helper@local-model.service\n")
        assert reaches_target(root, "jarvis-oracle.service")
        assert semantic_enable(root)
        cases += 1
        print("INSTALL_ALSO_INSTANCE_SPECIFIER_PULL_IN_AND_GUARD=PASS")

        # A safe unrelated unit remains allowed.
        root = base / "negative"
        make_base(root, candidate)
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=telemetry.service\n")
        assert not reaches_target(root, "jarvis-oracle.service")
        assert not semantic_enable(root)
        cases += 1
        print("UNRELATED_UNIT_NEGATIVE_CONTROL=PASS")

        # Cycles without the protected unit terminate and remain negative.
        root = base / "cycle"
        make_base(root, candidate)
        write(root / "usr/lib/systemd/system/helper.service",
              "[Unit]\nDescription=helper\n[Install]\nWantedBy=multi-user.target\nAlso=other.service\n")
        write(root / "usr/lib/systemd/system/other.service",
              "[Unit]\nDescription=other\n[Install]\nWantedBy=multi-user.target\nAlso=helper.service\n")
        write(root / "etc/systemd/system/jarvis-oracle.service.d/10-install.conf",
              "[Install]\nWantedBy=multi-user.target\nAlso=helper.service\n")
        assert not reaches_target(root, "jarvis-oracle.service")
        assert not semantic_enable(root)
        cases += 1
        print("NON_TARGET_CYCLE_NEGATIVE_CONTROL=PASS")

    version = subprocess.run(["systemctl", "--version"], check=True, capture_output=True, text=True).stdout.splitlines()[0]
    print(f"SYSTEMD_VERSION={version}")
    print("SYSTEMD_UNIT_PATHS=" + ",".join(system_unit_paths()))
    print(f"GRAPH_GUARD_CASES={cases}/{cases}_PASS")
    print("SYSTEMD_ROOT_ONLY_NO_LIVE_MANAGER_NO_SERVICE_START=PASS")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "--self-test":
        if len(argv) != 3:
            print("usage: helper --self-test CANDIDATE_UNIT", file=sys.stderr)
            return 2
        return self_test(Path(argv[2]))
    if len(argv) == 5 and argv[1] == "--check":
        root, unit, target = Path(argv[2]), argv[3], argv[4]
        try:
            result = reaches_target(root, unit, target)
        except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as exc:
            print(f"INSTALL_ALSO_GRAPH_CHECK_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
        print(f"INSTALL_ALSO_REACHES_{target}={'YES' if result else 'NO'}")
        return 0 if result else 1
    print("usage: helper --self-test CANDIDATE_UNIT | --check ROOT UNIT TARGET", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
