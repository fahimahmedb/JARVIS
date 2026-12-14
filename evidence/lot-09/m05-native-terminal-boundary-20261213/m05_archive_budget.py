"""M05 optional offline helpers: pinned toolchain and aggregate body budget.
No network, extraction, privileges or service. Caller must enforce each body
limit while receiving, count failed attempts too, and verify source Git trees.
"""
import hashlib
import os
import stat
from dataclasses import dataclass

CAP = 95_000_000
SOURCE = 'source'
PINS = {
    'node': (33053712, '42aa04922591ee5d4dbc7740d452621acf28508239daa512f5ee8c47ee224fdb'),
    'pnpm_native': (22823456, '8117d65f28e627e949d5fc65d63342266326826a56fa374317bf13fe1166a50e'),
    'pnpm_js': (1054122, 'f5173f6127cc505cdb36ec17719fe54a8511c6fd8560c7ceb4bf7c73e3b4458b'),
    'libatomic': (11602, '35d7ecdc48adf16588aaff2e502e1ad524adc122bdeb2a77671582b33f6ef5e6'),
}

@dataclass(frozen=True)
class Receipt:
    size: int
    sha256: str


def _budget(role, accepted, received, pins, cap, *, source_local=False):
    if type(source_local) is not bool:
        raise ValueError('UNKNOWN_SOURCE_ORIGIN')
    roles = set(pins) if source_local else set(pins) | {SOURCE}
    if role not in roles or role in accepted or not set(accepted) <= roles:
        raise ValueError('ROLE_OR_DUPLICATE')
    for key, size in accepted.items():
        if type(size) is not int or size <= 0 or (key in pins and size != pins[key][0]):
            raise ValueError('INVALID_ACCEPTED_SIZE')
    if type(received) is not int or not sum(accepted.values()) <= received <= cap:
        raise ValueError('INVALID_BODY_COUNTER')
    reserve = sum(size for key, (size, _) in pins.items()
                  if key not in accepted and key != role)
    available = cap - received - reserve
    # Keep one byte for the nonempty source if a toolchain archive is next.
    if role in pins and not source_local and SOURCE not in accepted:
        available -= 1
    if role in pins:
        if available < pins[role][0]:
            raise ValueError('INSUFFICIENT_AGGREGATE_BUDGET')
        return pins[role][0]
    if available <= 0:
        raise ValueError('INSUFFICIENT_AGGREGATE_BUDGET')
    return available


def body_limit(role, accepted, received, *, source_local=False):
    """Maximum next network body; local source never counts as a download."""
    return _budget(role, accepted, received, PINS, CAP, source_local=source_local)


def _fingerprint(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size,
            st.st_mtime_ns, st.st_ctime_ns)


def _verify(paths, received, pins, cap, *, source_local=False):
    if type(source_local) is not bool:
        raise ValueError('UNKNOWN_SOURCE_ORIGIN')
    # The caller owns an exclusive, private scratch and passes fixed paths.
    if set(paths) != set(pins) | {SOURCE}:
        raise ValueError('INCOMPLETE_OR_UNEXPECTED_ARCHIVES')
    if type(received) is not int or not 0 < received <= cap:
        raise ValueError('INVALID_BODY_COUNTER')
    out, opened, identities = {}, {}, set()
    try:
        total = 0
        for role, path in paths.items():
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            opened[role] = (fd, None)
            st = os.fstat(fd)
            opened[role] = (fd, st)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size <= 0:
                raise ValueError('NONPRIVATE_OR_EMPTY_ARCHIVE')
            ident = (st.st_dev, st.st_ino)
            if ident in identities:
                raise ValueError('DUPLICATE_ARCHIVE_INODE')
            identities.add(ident)
            if role in pins and st.st_size != pins[role][0]:
                raise ValueError('SIZE_PIN_' + role)
            if role == SOURCE and source_local:
                # Preserve the individual source_slice archive limit. This
                # local archive still consumes scratch, but not network body.
                if st.st_size > cap:
                    raise ValueError('LOCAL_SOURCE_ARCHIVE_CAP')
            else:
                total += st.st_size
            if total > received or total > cap:
                raise ValueError('AGGREGATE_BODY_CAP')
        for role, (fd, st) in opened.items():
            h = hashlib.sha256()
            left = st.st_size
            while left:
                chunk = os.read(fd, min(left, 1 << 20))
                if not chunk:
                    raise ValueError('SHORT_ARCHIVE_' + role)
                left -= len(chunk)
                h.update(chunk)
            if os.read(fd, 1) or _fingerprint(os.fstat(fd)) != _fingerprint(st):
                raise ValueError('CHANGED_ARCHIVE_' + role)
            digest = h.hexdigest()
            if role in pins and digest != pins[role][1]:
                raise ValueError('HASH_PIN_' + role)
            out[role] = Receipt(st.st_size, digest)
        return out
    finally:
        for fd, _ in opened.values():
            os.close(fd)


def verify_archives(paths, received, *, source_local=False):
    """Verify exact toolchain pins and aggregate sizes, not source identity.

    `received` must come from the acquisition wrapper's measured cumulative
    body bytes, including partial/failed attempts. This is not a network quota.
    The source digest is evidence only until the existing source_slice passes.
    source_local=True requires independently established local acquisition;
    it is never a fallback for an unknown or failed network receipt.
    """
    return _verify(paths, received, PINS, CAP, source_local=source_local)


class BodyFailure(ValueError):
    """Rejected acquisition; no automatic retry is authorized."""
    def __init__(self, reason, received, counter_complete, cleanup_proven):
        super().__init__(reason)
        self.received = received
        self.counter_complete = counter_complete
        self.cleanup_proven = cleanup_proven


def receive_body(stream, dest, limit, *, expected_size=None, expected_sha256=None):
    """Copy a caller-authorized binary response to a fresh private file.

    This enforces the file/body acceptance limit, not a network ingress quota.
    Caller must enforce transport limits, timeout and authority independently.
    Even the one-byte EOF probe may consume bytes; count them on rejection.
    """
    if type(limit) is not int or not 0 < limit <= CAP:
        raise ValueError('INVALID_BODY_LIMIT')
    if expected_size is not None and (type(expected_size) is not int or not 0 < expected_size <= limit):
        raise ValueError('INVALID_EXPECTED_SIZE')
    if expected_sha256 is not None and (type(expected_sha256) is not str or len(expected_sha256) != 64
            or any(c not in '0123456789abcdef' for c in expected_sha256)):
        raise ValueError('INVALID_EXPECTED_HASH')
    received, complete, accepted, own = 0, True, False, None
    failure, fd, created = None, None, False
    try:
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        created = True
        st = os.fstat(fd)
        own = (st.st_dev, st.st_ino)
        out = os.fdopen(fd, 'wb')
        fd = None
        with out:
            h = hashlib.sha256()
            while True:
                request = min(1 << 20, limit - received + 1)
                try:
                    chunk = stream.read(request)
                except BaseException:
                    complete = False
                    raise
                if type(chunk) is not bytes:
                    complete = False
                    raise ValueError('INVALID_BODY_CHUNK')
                received += len(chunk)
                if len(chunk) > request or received > limit:
                    raise ValueError('BODY_LIMIT_EXCEEDED')
                if not chunk:
                    break
                if out.write(chunk) != len(chunk):
                    raise ValueError('SHORT_BODY_WRITE')
                h.update(chunk)
            if received == 0 or (expected_size is not None and received != expected_size):
                raise ValueError('BODY_SIZE_PIN')
            digest = h.hexdigest()
            if expected_sha256 is not None and digest != expected_sha256:
                raise ValueError('BODY_HASH_PIN')
        accepted = True
        return Receipt(received, digest)
    except Exception as e:
        failure = e if isinstance(e, ValueError) else ValueError('BODY_IO_OR_OPEN_FAILED')
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        cleanup = not created
        if not accepted and own is not None:
            try:
                st = os.stat(dest, follow_symlinks=False)
                if (st.st_dev, st.st_ino) == own and stat.S_ISREG(st.st_mode):
                    os.unlink(dest)
                    cleanup = True
            except FileNotFoundError:
                cleanup = True
            except OSError:
                cleanup = False
    if failure is not None:
        raise BodyFailure(str(failure), received, complete, cleanup) from None
    raise RuntimeError('BODY_UNEXPECTED_TERMINAL')
