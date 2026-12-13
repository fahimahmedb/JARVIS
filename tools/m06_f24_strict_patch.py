#!/usr/bin/env python3
"""Generate an opt-in strict quick-snapshot candidate from the pinned Hermes source.

This never edits the checkout. The caller must supply an independent file
inventory and a quiescent synthetic/authorized home; this is not an OS sandbox,
coherent multi-DB snapshot, encryption, or permission to activate backups.
"""
import argparse
import hashlib
from pathlib import Path

PIN = "9a811b99d1112bf755cf1d6f16703408d71fe499"


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def patch_text(source):
    start = source.index("def create_quick_snapshot(\n")
    end = source.index("\ndef list_quick_snapshots(", start) if "\ndef list_quick_snapshots(" in source[start:] else source.index("\ndef _prune_quick_snapshots(", start)
    section = source[start:end]

    def edit(old, new, count=1):
        nonlocal section
        if section.count(old) != count:
            raise ValueError("unexpected pinned context: " + old[:80])
        section = section.replace(old, new)

    edit(
        "    max_file_size: Optional[int] = None,\n) -> Optional[str]:",
        "    max_file_size: Optional[int] = None,\n"
        "    strict: bool = False,\n"
        "    required_files: Optional[set[str]] = None,\n) -> Optional[str]:", 2,
    )
    edit("            max_file_size=max_file_size,\n", "            max_file_size=max_file_size,\n            strict=strict,\n            required_files=required_files,\n")
    edit(
        "    home = hermes_home or get_hermes_home()\n    with _backup_operation_lock(home):",
        "    home = hermes_home or get_hermes_home()\n"
        "    if strict:\n"
        "        if not required_files or (keep is not None and keep < 1):\n"
        "            raise ValueError('strict snapshot requires an inventory and keep >= 1')\n"
        "        if label and ('/' in label or '\\\\' in label):\n"
        "            raise ValueError('strict snapshot label must not contain path separators')\n"
        "        if (not home.is_dir() or home.resolve() != home.absolute()\n"
        "                or (home / '.backup.lock').is_symlink()\n"
        "                or _quick_snapshot_root(home).is_symlink()):\n"
        "            logger.error('Strict snapshot refused noncanonical home or control symlink')\n"
        "            return None\n"
        "    with _backup_operation_lock(home):",
    )
    edit(
        "    root = _quick_snapshot_root(home)\n\n    def _too_large",
        "    root = _quick_snapshot_root(home)\n"
        "    # Opt-in: copy exactly an independently supplied inventory, or fail closed.\n"
        "    # The caller must quiesce writers and authorize the home before capture.\n"
        "    required = frozenset(required_files or ())\n"
        "    if not strict and required_files is not None:\n"
        "        raise ValueError('required_files requires strict snapshot mode')\n"
        "    if strict:\n"
        "        if not required or any(\n"
        "            not isinstance(rel, str) or '\\\\' in rel\n"
        "            or any(part in ('', '.', '..') for part in rel.split('/'))\n"
        "            for rel in required\n"
        "        ):\n"
        "            raise ValueError('strict snapshot requires a nonempty relative file inventory')\n"
        "        if home.is_symlink() or root.is_symlink():\n"
        "            logger.error('Strict snapshot refused symlink home or snapshot root')\n"
        "            return None\n"
        "        for rel in sorted(required):\n"
        "            probe = home\n"
        "            for part in rel.split('/'):\n"
        "                probe = probe / part\n"
        "                if probe.is_symlink():\n"
        "                    logger.error('Strict snapshot refused symlink in %s', rel)\n"
        "                    return None\n\n"
        "    def _too_large",
    )
    edit(
        "    for rel in _QUICK_STATE_FILES:\n        src = home / rel\n",
        "    for rel in _QUICK_STATE_FILES:\n"
        "        if strict and rel not in required and not any(\n"
        "            item.startswith(rel + '/') for item in required\n"
        "        ):\n"
        "            continue\n"
        "        src = home / rel\n"
        "        if strict and src.is_symlink():\n"
        "            continue\n",
    )
    edit(
        "                sub_rel = sub.relative_to(home).as_posix()\n",
        "                sub_rel = sub.relative_to(home).as_posix()\n"
        "                if strict and (sub_rel not in required or sub.is_symlink()):\n"
        "                    continue\n",
    )
    edit(
        "        if not src.is_file():\n            continue\n\n        if _too_large(src, rel):",
        "        if not src.is_file() or (strict and rel not in required):\n"
        "            continue\n\n        if _too_large(src, rel):",
    )
    edit(
        "    if not manifest:\n        shutil.rmtree(staging_dir, ignore_errors=True)\n",
        "    if strict and (set(manifest) != required or failed_dbs or oversized_skipped):\n"
        "        logger.error(\n"
        "            'Strict snapshot refused incomplete inventory: missing=%s extra=%s',\n"
        "            sorted(required - set(manifest)), sorted(set(manifest) - required),\n"
        "        )\n"
        "        # Never publish or rotate the previous recovery source on this path.\n"
        "        shutil.rmtree(staging_dir)\n"
        "        return None\n\n"
        "    if not manifest:\n        shutil.rmtree(staging_dir, ignore_errors=True)\n",
    )
    return source[:start] + section + source[end:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Pinned Hermes backup.py")
    parser.add_argument("--output", type=Path, required=True, help="New candidate file; no overwrite")
    args = parser.parse_args()
    data = args.source.read_bytes()
    if blob(data) != PIN:
        raise SystemExit("PIN_MISMATCH " + blob(data))
    patched = patch_text(data.decode("utf-8")).encode("utf-8")
    compile(patched, str(args.output), "exec")
    with args.output.open("xb") as handle:
        handle.write(patched)
    print("CANDIDATE_BLOB", blob(patched), "SHA256", hashlib.sha256(patched).hexdigest())


if __name__ == "__main__":
    main()
