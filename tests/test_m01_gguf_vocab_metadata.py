import io
import struct
import unittest
from tools import m01_gguf_vocab_metadata as vocab


def string(b):
    return struct.pack('<Q', len(b)) + b


def entry(key, kind, value):
    return string(key.encode()) + struct.pack('<I', kind) + value


def full(extra=(), tensors=99):
    pairs = [
        entry('general.architecture', 8, string(b'qwen35')),
        entry('tokenizer.ggml.model', 8, string(b'gpt2')),
        entry('tokenizer.ggml.tokens', 9, struct.pack('<IQ',8,2)+string(b'a')+string(b'b')),
        entry('tokenizer.chat_template', 8, string(b'{{ messages }}')),
        entry('tokenizer.ggml.scores', 9, struct.pack('<IQff',6,2,1.0,2.0)),
    ] + list(extra)
    head = struct.pack('<4sIQQ', b'GGUF',3,tensors,len(pairs)) + b''.join(pairs)
    return head, head + b'UNREAD_TENSOR_DESCRIPTOR_AND_DATA'


class MetadataOnlyTests(unittest.TestCase):
    def test_exact_metadata_no_tensor_descriptors_read(self):
        head,data=full()
        f=io.BytesIO(data)
        out,info=vocab.derive(f)
        self.assertEqual(f.tell(),len(head))
        self.assertEqual(out,head[:8]+b'\0'*8+head[16:])
        self.assertEqual(info['original_tensor_count'],99)
        self.assertEqual(info['derived_tensor_count'],0)
        self.assertTrue(info['chat_template_present'])
        self.assertFalse(info['qualified'])

    def test_bad_header_or_truncation(self):
        head,data=full()
        for bad in (b'bad',b'XXXX'+data[4:],data[:4]+struct.pack('<I',2)+data[8:],head[:-1],full(tensors=0)[1]):
            with self.subTest(bad=bad[:24]),self.assertRaises(ValueError):
                vocab.derive(io.BytesIO(bad))

    def test_duplicate_split_and_unknown_type_refused(self):
        for extra in (entry('general.architecture',8,string(b'x')),
                      entry('split.count',4,struct.pack('<I',2)),
                      entry('extra',999,b''),
                      entry('extra',9,struct.pack('<IQ',9,1))):
            with self.subTest(extra=extra),self.assertRaises(ValueError):
                vocab.derive(io.BytesIO(full([extra])[1]))

    def test_oversized_string_or_array_refused(self):
        for extra in (entry('extra',8,struct.pack('<Q',vocab.MAX_METADATA+1)),
                      entry('extra',9,struct.pack('<IQ',0,vocab.MAX_ARRAY+1))):
            with self.subTest(extra=extra),self.assertRaises(ValueError):
                vocab.derive(io.BytesIO(full([extra])[1]))

    def test_missing_vocabulary_refused(self):
        pair=entry('general.architecture',8,string(b'qwen35'))
        data=struct.pack('<4sIQQ',b'GGUF',3,1,1)+pair
        with self.assertRaises(ValueError):
            vocab.derive(io.BytesIO(data))

    def test_required_metadata_types_refused(self):
        def packed(entries):
            return struct.pack('<4sIQQ', b'GGUF', 3, 99, len(entries)) + b''.join(entries)

        cases = {
            'architecture_must_be_string': [
                entry('general.architecture', 4, struct.pack('<I', 7)),
                entry('tokenizer.ggml.model', 8, string(b'gpt2')),
                entry('tokenizer.ggml.tokens', 9,
                      struct.pack('<IQ', 8, 2) + string(b'a') + string(b'b')),
            ],
            'tokenizer_model_must_be_string': [
                entry('general.architecture', 8, string(b'qwen35')),
                entry('tokenizer.ggml.model', 4, struct.pack('<I', 7)),
                entry('tokenizer.ggml.tokens', 9,
                      struct.pack('<IQ', 8, 2) + string(b'a') + string(b'b')),
            ],
            'tokens_must_be_array_of_strings': [
                entry('general.architecture', 8, string(b'qwen35')),
                entry('tokenizer.ggml.model', 8, string(b'gpt2')),
                entry('tokenizer.ggml.tokens', 9, struct.pack('<IQI', 4, 1, 7)),
            ],
            'tokens_must_be_array': [
                entry('general.architecture', 8, string(b'qwen35')),
                entry('tokenizer.ggml.model', 8, string(b'gpt2')),
                entry('tokenizer.ggml.tokens', 4, struct.pack('<I', 7)),
            ],
        }
        for label, entries in cases.items():
            with self.subTest(label=label), self.assertRaises(ValueError):
                vocab.derive(io.BytesIO(packed(entries)))


if __name__ == '__main__':
    unittest.main()
