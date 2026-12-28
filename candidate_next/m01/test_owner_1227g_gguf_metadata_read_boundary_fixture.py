#!/usr/bin/env python3
"""Positive and negative boundary tests for the candidate GGUF metadata reader.

All fixtures are tiny synthetic streams generated in memory: no network, no
filesystem data, no model loader, no tensor bytes. Positive cases prove the
reader stops exactly on the metadata chain boundary; negative cases prove a
truncated stream, a length overrun and an unsupported type each yield a
distinct structured diagnostic instead of any model measurement.
"""
import hashlib
import importlib.util
import io
import struct
import unittest
from pathlib import Path

from owner_1227g_gguf_metadata_read_boundary_fixture import (
    DIAGNOSTIC_STATUSES,
    MAX_ARRAY,
    MAX_KEY_BYTES,
    MAX_METADATA,
    SCOPE,
    STATUS_EXACT,
    STATUS_INVALID,
    STATUS_LENGTH,
    STATUS_TRUNCATED,
    STATUS_UNSUPPORTED,
    read_metadata,
)

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- fixtures

def u32(v):
    return struct.pack('<I', v)


def u64(v):
    return struct.pack('<Q', v)


def gs(b):
    """GGUF string: uint64 length + bytes."""
    if isinstance(b, str):
        b = b.encode()
    return u64(len(b)) + b


def header(tensors=1, kv=1, magic=b'GGUF', version=3):
    return magic + u32(version) + u64(tensors) + u64(kv)


def kv(key, kind, payload):
    return gs(key) + u32(kind) + payload


def valid_metadata(extra=(), kv_count=None, tensors=1):
    entries = [
        ('general.architecture', 8, gs('qwen2')),
        ('tokenizer.ggml.model', 8, gs('gpt2')),
        ('tokenizer.ggml.tokens', 9, u32(8) + u64(2) + gs('a') + gs('b')),
    ] + list(extra)
    count = len(entries) if kv_count is None else kv_count
    return header(tensors=tensors, kv=count) + b''.join(
        kv(k, t, p) for k, t, p in entries
    )


class CountingStream:
    """Bytes stream that records exactly how far the reader advanced."""

    def __init__(self, data):
        self.data = data
        self.pos = 0

    def read(self, n):
        chunk = self.data[self.pos:self.pos + n]
        self.pos += len(chunk)
        return chunk


def load_versioned_derive():
    path = ROOT / 'tools' / 'm01_gguf_vocab_metadata.py'
    spec = importlib.util.spec_from_file_location('versioned_m01_gguf', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- positive


class ExactChainTests(unittest.TestCase):
    def test_minimal_valid_chain_consumes_exactly_and_leaves_tail(self):
        meta = valid_metadata()
        tail = b'\x00' * 64  # stand-in tensor region: must stay untouched
        stream = CountingStream(meta + tail)
        result = read_metadata(stream)
        self.assertTrue(result['ok'])
        self.assertEqual(result['status'], STATUS_EXACT)
        self.assertEqual(result['bytes_consumed'], len(meta))
        self.assertEqual(stream.pos, len(meta))  # boundary: tail never read
        self.assertIsNone(result['model_measurement'])
        self.assertEqual(set(result['keys']), {
            'general.architecture', 'tokenizer.ggml.model',
            'tokenizer.ggml.tokens',
        })
        self.assertEqual(result['header'], {'version': 3, 'tensor_count': 1,
                                            'kv_count': 3})
        self.assertEqual(result['metadata_sha256'],
                         hashlib.sha256(meta).hexdigest())

    def test_all_supported_value_kinds_parse_exactly(self):
        entries = [
            ('u0', 0, struct.pack('<B', 1)),
            ('u1', 1, struct.pack('<b', -1)),
            ('u2', 2, struct.pack('<H', 2)),
            ('u3', 3, struct.pack('<h', -3)),
            ('u4', 4, u32(4)),
            ('u5', 5, struct.pack('<i', -5)),
            ('u6', 6, struct.pack('<f', 1.5)),
            ('u7', 7, b'\x01'),
            ('u10', 10, struct.pack('<Q', 10)),
            ('u11', 11, struct.pack('<q', -11)),
            ('u12', 12, struct.pack('<d', 2.25)),
            ('s8', 8, gs('text')),
            ('afix', 9, u32(2) + u64(2) + struct.pack('<HH', 7, 8)),
            ('astr', 9, u32(8) + u64(2) + gs('x') + gs('yz')),
        ]
        meta = valid_metadata(extra=entries)
        result = read_metadata(io.BytesIO(meta))
        self.assertTrue(result['ok'])
        self.assertEqual(result['status'], STATUS_EXACT)
        self.assertEqual(result['header']['kv_count'], 3 + len(entries))
        self.assertEqual(result['bytes_consumed'], len(meta))
        self.assertIn('afix', result['keys'])
        self.assertIn('astr', result['keys'])

    def test_empty_fixed_array_and_zero_length_string_are_exact(self):
        extra = [('empty_arr', 9, u32(4) + u64(0)),
                 ('empty_str', 8, u64(0))]
        meta = valid_metadata(extra=extra)
        result = read_metadata(io.BytesIO(meta))
        self.assertTrue(result['ok'])
        self.assertEqual(result['bytes_consumed'], len(meta))

    def test_conformance_with_versioned_derive_positive(self):
        versioned = load_versioned_derive()
        extra = [('tokenizer.chat_template', 8, gs('{% message %}'))]
        meta = valid_metadata(extra=extra)
        derived, info = versioned.derive(io.BytesIO(meta))
        result = read_metadata(io.BytesIO(meta))
        self.assertTrue(result['ok'])
        self.assertEqual(result['bytes_consumed'], info['metadata_bytes'])
        self.assertEqual(result['metadata_sha256'],
                         info['source_metadata_sha256'])
        self.assertEqual(result['header']['tensor_count'],
                         info['original_tensor_count'])
        self.assertEqual(result['header']['kv_count'], info['metadata_keys'])
        self.assertEqual('tokenizer.chat_template' in result['keys'],
                         info['chat_template_present'])
        self.assertTrue(info['chat_template_present'])
        # derive's tensor-free rewrite keeps metadata bytes in place.
        self.assertEqual(derived[8:16], b'\x00' * 8)
        self.assertEqual(derived[:8], meta[:8])
        self.assertEqual(derived[16:], meta[16:])
        self.assertFalse(info['qualified'])

    def test_conformance_with_versioned_derive_negative_diagnostics(self):
        versioned = load_versioned_derive()
        cases = [
            (valid_metadata()[:31], 'truncated GGUF metadata'),
            (valid_metadata(kv_count=9)[:-1], 'truncated GGUF metadata'),
        ]
        for data, message in cases:
            with self.assertRaises(ValueError) as ctx:
                versioned.derive(io.BytesIO(data))
            self.assertEqual(str(ctx.exception), message)
            result = read_metadata(CountingStream(data))
            self.assertFalse(result['ok'])
            self.assertEqual(result['message'], message)

        # Unsupported value type: derive raises, candidate diagnoses same text.
        bad = (header(kv=1) + gs('general.architecture') + u32(13))
        with self.assertRaises(ValueError) as ctx:
            versioned.derive(io.BytesIO(bad))
        result = read_metadata(CountingStream(bad))
        self.assertEqual(result['status'], STATUS_UNSUPPORTED)
        self.assertEqual(result['message'], str(ctx.exception))


# ---------------------------------------------------------------- negative


class TruncatedStreamTests(unittest.TestCase):
    def test_truncated_header(self):
        stream = CountingStream(header()[:10])
        result = read_metadata(stream)
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_TRUNCATED)
        self.assertEqual(result['message'], 'truncated GGUF metadata')
        self.assertEqual(result['stage'], 'header')
        self.assertEqual(result['bytes_consumed'], 0)
        self.assertEqual(stream.pos, 10)

    def test_truncated_key_length_field(self):
        data = header(kv=1) + b'\x03\x00\x00'  # 3 of the 8 length bytes
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_TRUNCATED)
        self.assertEqual(result['stage'], 'key')
        self.assertEqual(result['bytes_consumed'], 24)

    def test_truncated_string_body_within_bound(self):
        # Declared length 10 is admissible by every bound, but the stream
        # only carries 4 bytes: truncation, not a length-bound overrun.
        data = header(kv=1) + u64(10) + u64(10)[:4]
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_TRUNCATED)
        self.assertEqual(result['message'], 'truncated GGUF metadata')

    def test_truncated_inside_fixed_value(self):
        data = (header(kv=1) + gs('general.architecture') + u32(4)
                + b'\x01\x02')  # uint32 needs 4 bytes
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_TRUNCATED)
        self.assertEqual(result['stage'], 'value')

    def test_truncated_array_payload(self):
        data = (header(kv=1) + gs('tok') + u32(9) + u32(2) + u64(4)
                + struct.pack('<HH', 1, 2))  # 4 elements need 8 bytes
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_TRUNCATED)
        self.assertEqual(result['stage'], 'value')

    def test_truncated_inside_array_of_strings(self):
        data = (header(kv=1) + gs('tok') + u32(9) + u32(8) + u64(2)
                + gs('a') + u64(5) + b'ab')  # second string short
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_TRUNCATED)
        self.assertEqual(result['stage'], 'value')


class LengthOverrunTests(unittest.TestCase):
    def test_key_length_over_bound(self):
        # Declared key length exceeds the 1024-byte key bound before any
        # body read: a length overrun, distinct from truncation.
        data = header(kv=1) + u64(MAX_KEY_BYTES + 1)
        stream = CountingStream(data)
        result = read_metadata(stream)
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_LENGTH)
        self.assertEqual(result['message'], 'GGUF string bound exceeded')
        self.assertEqual(result['stage'], 'key')
        self.assertEqual(result['bytes_consumed'], 32)  # u64 read before check
        self.assertEqual(stream.pos, len(data))  # no body over-read attempted

    def test_cumulative_metadata_bound_on_tiny_fixture(self):
        # max_metadata only lowers the versioned bound so the cumulative
        # read guard is reachable without a 32 MiB fixture.
        key = 'k' * 30
        data = header(kv=1) + gs(key) + b'\x00' * 30
        result = read_metadata(CountingStream(data), max_metadata=40)
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_LENGTH)
        self.assertEqual(result['message'], 'GGUF metadata bound exceeded')
        self.assertEqual(result['stage'], 'key')
        self.assertEqual(result['bytes_consumed'], 32)

    def test_array_count_bound(self):
        data = (header(kv=1) + gs('tok') + u32(9) + u32(4)
                + u64(MAX_ARRAY + 1))
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_LENGTH)
        self.assertEqual(result['message'], 'GGUF array bound exceeded')
        self.assertEqual(result['stage'], 'value')

    def test_string_body_read_guard_on_small_bound(self):
        data = header(kv=1) + gs('general.architecture') + u32(8) + u64(50)
        result = read_metadata(CountingStream(data), max_metadata=70)
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_LENGTH)
        self.assertEqual(result['message'], 'GGUF metadata bound exceeded')
        self.assertEqual(result['stage'], 'value')

    def test_max_metadata_cannot_raise_versioned_bound(self):
        with self.assertRaises(ValueError):
            read_metadata(io.BytesIO(b''), max_metadata=MAX_METADATA + 1)
        with self.assertRaises(ValueError):
            read_metadata(io.BytesIO(b''), max_metadata=-1)
        with self.assertRaises(ValueError):
            read_metadata(io.BytesIO(b''), max_metadata='64')

    def test_exact_vs_truncated_vs_overrun_are_distinct(self):
        """Core discrimination: same key structure, three outcomes."""
        key = 'general.architecture'
        exact = read_metadata(
            CountingStream(valid_metadata()))
        truncated = read_metadata(
            CountingStream(header(kv=1) + gs(key) + u32(8) + u64(8) + b'qwen'))
        overrun = read_metadata(
            CountingStream(header(kv=1) + u64(MAX_KEY_BYTES + 1)))
        statuses = {r['status'] for r in (exact, truncated, overrun)}
        self.assertEqual(statuses, {STATUS_EXACT, STATUS_TRUNCATED,
                                    STATUS_LENGTH})
        self.assertTrue(exact['ok'])
        self.assertFalse(truncated['ok'])
        self.assertFalse(overrun['ok'])
        self.assertNotEqual(truncated['message'], overrun['message'])


class UnsupportedTypeTests(unittest.TestCase):
    def test_unsupported_value_type(self):
        data = header(kv=1) + gs('general.architecture') + u32(13)
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_UNSUPPORTED)
        self.assertEqual(result['message'], 'unsupported GGUF metadata type')
        self.assertEqual(result['stage'], 'value')

    def test_unsupported_array_element_type(self):
        data = (header(kv=1) + gs('general.architecture') + u32(9)
                + u32(13) + u64(2))
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_UNSUPPORTED)
        self.assertEqual(result['message'], 'unsupported GGUF array type')
        self.assertEqual(result['stage'], 'value')

    def test_nested_array_element_type_rejected(self):
        data = (header(kv=1) + gs('general.architecture') + u32(9)
                + u32(9) + u64(1))
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_UNSUPPORTED)
        self.assertEqual(result['message'], 'unsupported GGUF array type')


class InvalidStructureTests(unittest.TestCase):
    def test_header_variants_rejected(self):
        bad_headers = [
            header(magic=b'XGGU'),
            header(version=2),
            header(version=4),
            header(tensors=0),
            header(kv=0),
            header(kv=4097),
            header(tensors=1000001),
        ]
        for data in bad_headers:
            result = read_metadata(CountingStream(data))
            self.assertFalse(result['ok'], data)
            self.assertEqual(result['status'], STATUS_INVALID)
            self.assertEqual(result['message'],
                             'expected full single-file little-endian GGUF v3')
            self.assertEqual(result['stage'], 'header')

    def test_duplicate_empty_and_split_keys_rejected(self):
        variants = [
            header(kv=2) + gs('dup') + u32(4) + u32(1)
            + gs('dup') + u32(4) + u32(2),
            header(kv=1) + gs('') + u32(4) + u32(1),
            header(kv=1) + gs('split.foo') + u32(4) + u32(1),
        ]
        for data in variants:
            result = read_metadata(CountingStream(data))
            self.assertFalse(result['ok'])
            self.assertEqual(result['status'], STATUS_INVALID)
            self.assertEqual(result['message'],
                             'duplicate, empty or split GGUF metadata key')
            self.assertEqual(result['stage'], 'key')

    def test_missing_required_key_rejected(self):
        data = header(kv=1) + gs('general.architecture') + u32(8) + gs('llama')
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_INVALID)
        self.assertEqual(result['message'],
                         'required architecture/vocabulary metadata missing')
        self.assertEqual(result['stage'], 'required')

    def test_invalid_utf8_key_rejected(self):
        data = header(kv=1) + gs(b'\xff\xfe') + u32(4) + u32(1)
        result = read_metadata(CountingStream(data))
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], STATUS_INVALID)
        self.assertEqual(result['message'],
                         'invalid UTF-8 GGUF metadata key')
        self.assertEqual(result['stage'], 'key')


class DiagnosticContractTests(unittest.TestCase):
    def test_every_failure_is_a_structured_diagnostic_not_a_measurement(self):
        failures = [
            header()[:10],
            header(kv=1) + u64(MAX_KEY_BYTES + 1),
            header(kv=1) + gs('k') + u32(13),
            header(kv=1) + gs('k') + u32(9) + u32(13) + u64(1),
            b'ZZZZ' + header()[4:],
            header(kv=1) + gs('k'),
        ]
        for data in failures:
            result = read_metadata(CountingStream(data))
            self.assertFalse(result['ok'])
            self.assertIn(result['status'], DIAGNOSTIC_STATUSES)
            self.assertIsNone(result['model_measurement'])
            self.assertEqual(result['scope'], SCOPE)
            self.assertIn('message', result)
            self.assertIn('stage', result)
            self.assertIn('bytes_consumed', result)
            self.assertNotIn('tokens', result)
            self.assertNotIn('weights', result)

    def test_success_carries_no_model_measurement_either(self):
        result = read_metadata(io.BytesIO(valid_metadata()))
        self.assertIsNone(result['model_measurement'])
        self.assertEqual(result['scope'], SCOPE)

    def test_status_constants_are_disjoint(self):
        all_statuses = {STATUS_EXACT} | set(DIAGNOSTIC_STATUSES)
        self.assertEqual(len(all_statuses), 5)
        self.assertNotIn(STATUS_EXACT, DIAGNOSTIC_STATUSES)


if __name__ == '__main__':
    unittest.main()
