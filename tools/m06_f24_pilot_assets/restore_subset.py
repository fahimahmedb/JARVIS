def _snapshot_epochs_restorable(files, entry_paths) -> bool:
    """False (logged) when any listed ``state.db`` destination cannot prove its runtime epoch."""
    for rel in files:
        entry = entry_paths(rel)
        if entry and entry[0].exists() and "state.db" in (entry[1].name, entry[1].resolve().name):
            try:
                _restore_destination_epoch(entry[1])
            except OSError as exc:
                logger.error("%s", exc)
                return False
    return True

def quick_snapshot_dir(snapshot_id: str, hermes_home: Optional[Path] = None) -> Optional[Path]:
    """The directory of a restorable quick snapshot, or None for an invalid or missing id."""
    root = _quick_snapshot_root(hermes_home)
    # Security: reject snapshot_id values that contain path separators or
    # traversal sequences so that `root / snapshot_id` stays inside root.
    if not snapshot_id or "/" in snapshot_id or "\\" in snapshot_id or snapshot_id in (".", ".."):
        logger.error("Invalid snapshot_id: %s", snapshot_id)
        return None
    snap_dir = root / snapshot_id
    # Confirm the resolved path is still inside root (handles symlinks etc.)
    try:
        snap_dir.resolve().relative_to(root.resolve())
    except ValueError:
        logger.error("Snapshot path traversal blocked for id: %s", snapshot_id)
        return None
    if not snap_dir.is_dir() or not (snap_dir / "manifest.json").exists():
        return None
    return snap_dir

def _restore_quick_snapshot_exclusive(snapshot_id: str, home: Path) -> bool:
    """Restore state from a quick snapshot while ``home`` is reserved."""
    from gateway.runtime_ownership import exclusive_maintenance
    snap_dir = quick_snapshot_dir(snapshot_id, home)
    if snap_dir is None:
        return False
    with open(snap_dir / "manifest.json", encoding="utf-8-sig") as f:
        meta = json.load(f)

    snap_res, home_res = snap_dir.resolve(), home.resolve()

    def _entry_paths(rel: str) -> Optional[tuple[Path, Path]]:
        # Security: reject absolute paths and traversals in manifest entries
        src, dst = snap_dir / rel, home / rel
        if not src.resolve().is_relative_to(snap_res):
            return None
        if not dst.resolve().is_relative_to(home_res):
            # Named profiles may deliberately share the machine-root auth store via an
            # auth.json symlink. Let only that exact trusted alias reach _restore_auth_json;
            # every other manifest destination outside the profile remains a traversal.
            if rel != "auth.json" or not _is_trusted_root_auth_alias(dst, home):
                return None
        return src, dst

    homes = {home}
    for rel in meta.get("files", {}):
        entry = _entry_paths(rel)
        if entry and entry[1].suffix == ".db":
            homes.update([entry[1].absolute().parent, entry[1].resolve().parent])
    with exclusive_maintenance(homes):
        # Epoch safety is a whole-profile preflight: copying config first would
        # both partially roll back the profile and report a refused DB as success.
        if not _snapshot_epochs_restorable(meta.get("files", {}), _entry_paths):
            return False

        restored = 0
        auth_restore_failed = False
        for rel in meta.get("files", {}):
            entry = _entry_paths(rel)
            if entry is None:
                logger.error("Manifest path traversal blocked: %s", rel)
                if rel == "auth.json":
                    auth_restore_failed = True
                continue
            src, dst = entry
            if not src.exists():
                if rel == "auth.json":
                    logger.error("Snapshot auth.json listed in manifest is missing: %s", src)
                    auth_restore_failed = True
                continue

            dst.parent.mkdir(parents=True, exist_ok=True)
            if _restore_snapshot_entry(rel, src, dst):
                restored += 1
            elif rel == "auth.json":
                auth_restore_failed = True

    logger.info("Restored %d files from snapshot %s", restored, snapshot_id)
    return restored > 0 and not auth_restore_failed

def _restore_snapshot_entry(rel: str, src: Path, dst: Path) -> bool:
    """Publish one quick-snapshot file over ``dst``; False (logged) when refused or failed."""
    try:
        if dst.suffix == ".db":
            # Restore through SQLite backup API so live connections
            # (gateway, dashboard, another CLI session) see the
            # restored data instead of continuing to serve stale
            # cached pages from a replaced inode (issue #65942).
            if not _safe_restore_db(src, dst):
                # Refused, failed, or source failed its integrity check:
                # dst left as it was. Count as a failure, not a restore.
                logger.error("Failed to restore %s: refused or source integrity check failed (see previous log)", rel)
                return False
        elif rel == "auth.json":
            # Refresh tokens for these OAuth providers rotate on use. A historical
            # snapshot can therefore contain a spent pair even though the current
            # auth.json has the live successor. Restore the historical auth state
            # while retaining that live single-use grant under the auth-store lock.
            if not _restore_auth_json(src, dst):
                logger.error("Failed to restore %s safely", rel)
                return False
        else:
            shutil.copy2(src, dst)
            if dst.name == "config.yaml":  # the snapshot copy carries the mode it was taken with
                drop_other_access(dst)
            elif dst.name == ".env":  # secrets file: owner-only, as `hermes import` leaves it
                os.chmod(dst, 0o600)
        return True
    except (OSError, PermissionError) as exc:
        logger.error("Failed to restore %s: %s", rel, exc)
        return False

