import unittest

from server_generation_witness import reduce_generation, MAX_LOG_BYTES

# Redacted structural mirror of the observed Oracle log; not a new inference.
def example(task=0, slot=0):
    return f"""0.08.283.924 I srv  llama_server: model loaded
0.10.424.774 I slot launch_slot_: id {slot:2} | task {task} | processing task, is_child = 0
0.16.218.206 I slot print_timing: id {slot:2} | task {task} | prompt processing, n_tokens =     86, progress = 0.14, t =   5.79 s / 14.84 tokens per second
1.01.398.331 I slot print_timing: id {slot:2} | task {task} | prompt eval time =   42252.91 ms /   602 tokens (   70.19 ms per token,    14.25 tokens per second)
1.01.398.343 I slot print_timing: id {slot:2} | task {task} |        eval time =    8720.61 ms /    27 tokens (  335.41 ms per token,     2.98 tokens per second)
1.01.398.344 I slot print_timing: id {slot:2} | task {task} |       total time =   50973.52 ms /   629 tokens
1.01.398.434 I slot      release: id {slot:2} | task {task} | stop processing: n_tokens = 628, truncated = 0
""".encode()

class Proof(unittest.TestCase):
    def test_one_actual_shape(self):
        value = reduce_generation(example(), 1)
        self.assertEqual(value["generations"][0]["generated_tokens"], 27)
        self.assertNotIn("PASS", value)
    def test_two_serial_generations_same_slot(self):
        value = reduce_generation(example(0) + example(2), 2)
        self.assertEqual([x["task"] for x in value["generations"]], [0, 2])
    def test_first_run_never_finished(self):
        with self.assertRaises(ValueError): reduce_generation(b"\n".join(example().splitlines()[:3]), 1)
    def test_no_reused_task(self):
        with self.assertRaises(ValueError): reduce_generation(example()+example(), 2)
    def test_no_oversized_input(self):
        with self.assertRaises(ValueError): reduce_generation(b"x" * (MAX_LOG_BYTES+1), 1)
    def test_count_is_exact(self):
        with self.assertRaises(ValueError): reduce_generation(example(0)+example(2), 1)
    def test_no_truncation(self):
        with self.assertRaises(ValueError): reduce_generation(example().replace(b"truncated = 0", b"truncated = 1"), 1)
    def test_no_child(self):
        with self.assertRaises(ValueError): reduce_generation(example().replace(b"is_child = 0", b"is_child = 1"), 1)
    def test_reject_inconsistent_number(self):
        with self.assertRaises(ValueError): reduce_generation(example().replace(b"629 tokens", b"628 tokens"), 1)
    def test_reject_unbound_slot(self):
        with self.assertRaises(ValueError): reduce_generation(example().replace(b"id  0 | task 0 | stop", b"id  1 | task 0 | stop"), 1)
    def test_reject_unknown_event_format(self):
        with self.assertRaises(ValueError): reduce_generation(example().replace(b"is_child = 0", b"is_child is 0"), 1)
    def test_declared_count_type(self):
        with self.assertRaises(ValueError): reduce_generation(example(), True)

if __name__ == "__main__":
    unittest.main()
