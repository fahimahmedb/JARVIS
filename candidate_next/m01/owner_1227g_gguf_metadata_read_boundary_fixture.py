#!/usr/bin/env python3
"""Candidate reader for GGUF v3 metadata read boundaries on in-memory streams.

DEV_CANDIDATE_ONLY: local, reversible, no network, no filesystem access,
no model loader and no tensor read. The reader mirrors the read helpers of
the versioned ``derive`` function in ``tools/m01_gguf_vocab_metadata.py``
(``read`` / ``u32`` / ``u64`` / ``string`` / ``value``) so that small
synthetic streams generated in memory can distinguish an exact metadata
chain from a length overrun.

Every boundary violation produces a structured diagnostic (dict with
``ok``/``status``/``message``/``stage``/``bytes_consumed``), never a
model measurement: statuses are

- ``METADATA_EXACT``            the whole header + kv chain parsed and
                                 reading stopped exactly at the metadata
                                 boundary (tensor region never touched),
- ``TRUNCATED_METADATA``        the stream ended before the declared
                                length already admitted by the bounds,
- ``LENGTH_BOUND_EXCEEDED``      a declared length exceeds an applicable
                                bound before any over-read could occur,
- ``UNSUPPORTED_TYPE``          a value or array element type outside
                                the supported GGUF metadata types,
- ``INVALID_STRUCTURE``         header/key/required-metadata violation.

The ``max_metadata`` parameter may only lower (never raise) the versioned
``MAX_METADATA`` bound so tiny fixtures can exercise the cumulative
metadata-bound guard; all other bounds are the exact versioned values.
"""
import hashlib
import struct

# Boundary constants: identical values to the versioned derive contract.
MAX_METADATA = 32 * 1024**2
MAX_KEYS = 4096
MAX_ARRAY = 1_000_000
MAX_KEY_BYTES = 1024
MAX_TENSORS = 1_000_000
FIXED = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
REQUIRED = {'general.architecture', 'tokenizer.ggml.model', 'tokenizer.ggml.tokens'}

STATUS_EXACT = 'METADATA_EXACT'
STATUS_TRUNCATED = 'TRUNCATED_METADATA'
STATUS_LENGTH = 'LENGTH_BOUND_EXCEEDED'
STATUS_UNSUPPORTED = 'UNSUPPORTED_TYPE'
STATUS_INVALID = 'INVALID_STRUCTURE'
DIAGNOSTIC_STATUSES = frozenset(
    {STATUS_TRUNCATED, STATUS_LENGTH, STATUS_UNSUPPORTED, STATUS_INVALID}
)
SCOPE = 'metadata_boundary_diagnostic_not_model_measurement'


class _Boundary(Exception):
    """Internal structured-boundary signal; never escapes read_metadata."""

    def __init__(self, status, message, stage):
        super().__init__(message)
        self.status = status
        self.message = message
        self.stage = stage


def read_metadata(stream, *, max_metadata=MAX_METADATA):
    """Parse only the metadata chain of an in-memory GGUF v3 stream.

    ``stream`` needs a ``read(n)`` method (e.g. ``io.BytesIO``). Returns a
    structured dict on success or on any boundary violation. On success the
    reader stops exactly after the last kv value: tensor region bytes are
    never requested, so no model measurement can be produced here.
    """
    if type(max_metadata) is not int or not 0 <= max_metadata <= MAX_METADATA:
        raise ValueError('max_metadata must be an int within MAX_METADATA')

    raw = bytearray()

    def stop(status, message, stage):
        raise _Boundary(status, message, stage)

    def read(n, stage):
        # Same guard order as the versioned derive helper: the cumulative
        # metadata bound is checked before any byte is requested.
        if type(n) is not int or n < 0 or len(raw) + n > max_metadata:
            stop(STATUS_LENGTH, 'GGUF metadata bound exceeded', stage)
        b = stream.read(n)
        if len(b) != n:
            stop(STATUS_TRUNCATED, 'truncated GGUF metadata', stage)
        raw.extend(b)
        return b

    def u32(stage):
        return struct.unpack('<I', read(4, stage))[0]

    def u64(stage):
        return struct.unpack('<Q', read(8, stage))[0]

    def string(stage, limit):
        n = u64(stage)
        if n > limit:
            stop(STATUS_LENGTH, 'GGUF string bound exceeded', stage)
        return read(n, stage)

    def value(stage):
        kind = u32(stage)
        if kind in FIXED:
            read(FIXED[kind], stage)
        elif kind == 8:
            string(stage, max_metadata)
        elif kind == 9:
            elem, n = u32(stage), u64(stage)
            if n > MAX_ARRAY:
                stop(STATUS_LENGTH, 'GGUF array bound exceeded', stage)
            if elem in FIXED:
                read(n * FIXED[elem], stage)
            elif elem == 8:
                for _ in range(n):
                    string(stage, max_metadata)
            else:
                stop(STATUS_UNSUPPORTED, 'unsupported GGUF array type', stage)
        else:
            stop(STATUS_UNSUPPORTED, 'unsupported GGUF metadata type', stage)

    try:
        magic, version, tensors, kv = struct.unpack('<4sIQQ', read(24, 'header'))
        if (magic != b'GGUF' or version != 3
                or not 1 <= tensors <= MAX_TENSORS or not 1 <= kv <= MAX_KEYS):
            stop(STATUS_INVALID, 'expected full single-file little-endian GGUF v3',
                 'header')
        keys = []
        seen = set()
        for _ in range(kv):
            key_bytes = string('key', MAX_KEY_BYTES)
            try:
                key = key_bytes.decode('utf-8')
            except UnicodeDecodeError:
                stop(STATUS_INVALID, 'invalid UTF-8 GGUF metadata key', 'key')
            if not key or key in seen or key.startswith('split.'):
                stop(STATUS_INVALID, 'duplicate, empty or split GGUF metadata key',
                     'key')
            seen.add(key)
            keys.append(key)
            value('value')
        if not REQUIRED.issubset(seen):
            stop(STATUS_INVALID,
                 'required architecture/vocabulary metadata missing', 'required')
    except _Boundary as exc:
        return {
            'ok': False,
            'status': exc.status,
            'message': exc.message,
            'stage': exc.stage,
            'bytes_consumed': len(raw),
            'scope': SCOPE,
            'model_measurement': None,
        }

    return {
        'ok': True,
        'status': STATUS_EXACT,
        'message': None,
        'stage': None,
        'bytes_consumed': len(raw),
        'header': {
            'version': version,
            'tensor_count': tensors,
            'kv_count': kv,
        },
        'keys': keys,
        'metadata_sha256': hashlib.sha256(bytes(raw)).hexdigest(),
        'scope': SCOPE,
        'model_measurement': None,
    }
