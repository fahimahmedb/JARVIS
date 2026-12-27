#!/usr/bin/env python3
"""Derive a tensor-free GGUF vocabulary artifact from a pinned GGUF v3 stream.

No model loader, inference, network, download or filesystem mutation here.
The caller must validate original artifact identity and use the derived
artifact ONLY with the native vocab-only tokenizer. Metadata is preserved
byte-for-byte; the tensor count is set to zero, and no tensor descriptors or
tensor bytes are copied. This is not a new inference-model artifact.
"""
import hashlib
import struct

MAX_METADATA = 32 * 1024**2
MAX_KEYS = 4096
MAX_ARRAY = 1_000_000
FIXED = {0:1, 1:1, 2:2, 3:2, 4:4, 5:4, 6:4, 7:1, 10:8, 11:8, 12:8}
REQUIRED = {'general.architecture', 'tokenizer.ggml.model', 'tokenizer.ggml.tokens'}


def derive(stream):
    raw = bytearray()
    def read(n):
        if type(n) is not int or n < 0 or len(raw) + n > MAX_METADATA:
            raise ValueError('GGUF metadata bound exceeded')
        b = stream.read(n)
        if len(b) != n:
            raise ValueError('truncated GGUF metadata')
        raw.extend(b)
        return b

    def u32():
        return struct.unpack('<I', read(4))[0]

    def u64():
        return struct.unpack('<Q', read(8))[0]

    def string(limit=MAX_METADATA):
        n = u64()
        if n > limit:
            raise ValueError('GGUF string bound exceeded')
        return read(n)

    def value(kind, expected_array_elem=None):
        if kind in FIXED:
            read(FIXED[kind])
        elif kind == 8:
            string()
        elif kind == 9:
            elem, n = u32(), u64()
            if n > MAX_ARRAY:
                raise ValueError('GGUF array bound exceeded')
            if expected_array_elem is not None and elem != expected_array_elem:
                raise ValueError('invalid required GGUF array element type')
            if elem in FIXED:
                read(n * FIXED[elem])
            elif elem == 8:
                for _ in range(n):
                    string()
            else:
                raise ValueError('unsupported GGUF array type')
        else:
            raise ValueError('unsupported GGUF metadata type')

    magic, version, tensors, kv = struct.unpack('<4sIQQ', read(24))
    if magic != b'GGUF' or version != 3 or not 1 <= tensors <= 1000000 or not 1 <= kv <= MAX_KEYS:
        raise ValueError('expected full single-file little-endian GGUF v3')
    keys = set()
    for _ in range(kv):
        key = string(1024).decode('utf-8')
        if not key or key in keys or key.startswith('split.'):
            raise ValueError('duplicate, empty or split GGUF metadata key')
        keys.add(key)
        kind = u32()
        if key in ('general.architecture', 'tokenizer.ggml.model') and kind != 8:
            raise ValueError('required GGUF metadata must be string')
        if key == 'tokenizer.ggml.tokens' and kind != 9:
            raise ValueError('tokenizer vocabulary must be a string array')
        value(kind, expected_array_elem=8 if key == 'tokenizer.ggml.tokens' else None)
    if not REQUIRED.issubset(keys):
        raise ValueError('required architecture/vocabulary metadata missing')
    original = bytes(raw)
    derived = original[:8] + struct.pack('<Q', 0) + original[16:]
    return derived, {
        'scope': 'tensor_free_derived_metadata_not_inference_weights',
        'version': version, 'original_tensor_count': tensors,
        'derived_tensor_count': 0, 'metadata_keys': kv,
        'metadata_bytes': len(original),
        'source_metadata_sha256': hashlib.sha256(original).hexdigest(),
        'derived_sha256': hashlib.sha256(derived).hexdigest(),
        'chat_template_present': 'tokenizer.chat_template' in keys,
        'qualified': False,
    }
