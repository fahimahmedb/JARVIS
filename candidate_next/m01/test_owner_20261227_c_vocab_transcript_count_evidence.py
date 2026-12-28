import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from owner_20261227_c_vocab_transcript_count_evidence import parse_vocab_evidence

H1 = "a" * 64
H2 = "b" * 64
HASHES = {"baseline": H1, "compact": H2}
PASS = "PASS_SCOPE_M01_NATIVE_VOCAB_ONLY_RAW_COUNTS_NOT_FORMATTED_CHAT"


def count_line(label, h, bytes_, tokens, elapsed="0.125"):
    return (
        f"NATIVE_RAW_QWEN_COUNT {label} bytes {bytes_} tokens {tokens} "
        f"sha256 {h} elapsed_s {elapsed}"
    )


def transcript(base_tokens=100, compact_tokens=80, base_elapsed="0.125"):
    return "\n".join([
        "unrelated diagnostic",
        "VOCAB_ONLY_MARKERS ['vocab only - skipping tensors']",
        count_line("baseline", H1, 400, base_tokens, base_elapsed),
        "CGROUP_PEAK_BYTES 12345",
        count_line("compact", H2, 210, compact_tokens, "0.0"),
        PASS,
    ]) + "\n"


class VocabEvidenceTests(unittest.TestCase):
    def test_positive_and_negative_signed_difference(self):
        positive = parse_vocab_evidence(transcript(120, 80), HASHES)
        self.assertEqual(positive["status"], "RAW_STRING_COUNTS_ONLY")
        self.assertEqual(positive["baseline"]["tokens"], 120)
        self.assertEqual(positive["baseline"]["bytes"], 400)
        self.assertEqual(positive["compact"]["tokens"], 80)
        self.assertEqual(positive["compact"]["sha256"], H2)
        self.assertEqual(positive["compact_token_difference"], 40)
        self.assertEqual(positive["compact"]["elapsed_s"], 0.0)

        negative = parse_vocab_evidence(transcript(100, 130), HASHES)
        self.assertEqual(negative["compact_token_difference"], -30)

    def test_rejections(self):
        good = transcript()
        baseline = count_line("baseline", H1, 400, 100, "0.125")
        compact = count_line("compact", H2, 210, 80, "0.0")
        self.assertIn(baseline, good)
        self.assertIn(compact, good)
        cases = {
            "missing baseline": good.replace(baseline + "\n", ""),
            "missing compact": good.replace(compact + "\n", ""),
            "duplicate baseline": good.replace(
                compact, baseline + "\n" + compact
            ),
            "duplicate compact": good.replace(
                compact, compact + "\n" + compact
            ),
            "extra label": good.replace(
                compact, count_line("extra", H2, 1, 1) + "\n" + compact
            ),
            "malformed count line": good.replace(
                compact, "NATIVE_RAW_QWEN_COUNT compact bytes 210"
            ),
            "malformed hash": good.replace(H1, "z" * 64),
            "short hash": good.replace(H1, "a" * 63),
            "hash mismatch": good.replace(H2, "c" * 64),
            "swapped hashes": good.replace(H1, "TMP").replace(H2, H1).replace("TMP", H2),
            "zero tokens": good.replace("tokens 80", "tokens 0"),
            "zero bytes": good.replace("bytes 210", "bytes 0"),
            "nan elapsed": good.replace("elapsed_s 0.125", "elapsed_s nan"),
            "inf elapsed": good.replace("elapsed_s 0.125", "elapsed_s inf"),
            "negative elapsed": good.replace("elapsed_s 0.125", "elapsed_s -1.0"),
            "malformed elapsed": good.replace("elapsed_s 0.125", "elapsed_s abc"),
            "missing terminal": good.replace(PASS + "\n", ""),
            "duplicate terminal": good + PASS + "\n",
            "terminal not final": good.replace(PASS + "\n", PASS + "\ndiagnostic\n"),
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    parse_vocab_evidence(text, HASHES)

    def test_rejects_bad_expected_hash_map(self):
        for bad in (
            {"baseline": H1},
            {"baseline": H1, "compact": H2, "extra": H1},
            {"baseline": "short", "compact": H2},
            {"baseline": H1, "compact": H2.upper()},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_vocab_evidence(transcript(), bad)


if __name__ == "__main__":
    unittest.main()
