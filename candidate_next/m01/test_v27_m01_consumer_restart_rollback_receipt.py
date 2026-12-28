import sys, json, unittest, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_m01_consumer_restart_rollback_receipt as mod
import consumer_8f73b84c99a6 as consumer


class RollbackRetentionTests(unittest.TestCase):
    PAYLOAD = consumer.RECEIPT_FIXTURE_JSON

    def setUp(self):
        self.state = mod.ConsumerState()
        self.turn = "turn-001"

    def test_nominal_apply_retains_receipt(self):
        r = self.state.apply_on_restart(self.turn, self.PAYLOAD)
        self.assertEqual(r.consumer_id, mod.CONSUMER_ID)
        self.assertEqual(r.turn_id, self.turn)
        self.assertEqual(r.effect_digest, mod._digest(self.PAYLOAD))
        self.assertIsNotNone(self.state.get_retained(self.turn))

    def test_apply_refused_fails_closed(self):
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            self.state.apply_on_restart(self.turn, '{"revoked": true}')
        self.assertEqual(ctx.exception.reason, "CONSUMER_REFUSED")
        self.assertIsNone(self.state.get_retained(self.turn))

    def test_persistence_round_trip_survives_restart(self):
        self.state.apply_on_restart(self.turn, self.PAYLOAD)
        restarted = mod.ConsumerState.deserialize(self.state.serialize())
        r = restarted.get_retained(self.turn)
        self.assertIsNotNone(r)
        self.assertEqual(r.consumer_id, mod.CONSUMER_ID)
        self.assertEqual(r.turn_id, self.turn)
        self.assertEqual(r.effect_digest, mod._digest(self.PAYLOAD))
        self.assertEqual(r.payload, self.PAYLOAD)

    def test_restart_duplicate_no_double_apply(self):
        r1 = self.state.apply_on_restart(self.turn, self.PAYLOAD)
        r2 = self.state.apply_on_restart(self.turn, "different payload")
        self.assertIs(r1, r2)
        self.assertEqual(r2.effect_digest, mod._digest(self.PAYLOAD))

    def test_restart_after_serialize_duplicate_preserved(self):
        self.state.apply_on_restart(self.turn, self.PAYLOAD)
        restarted = mod.ConsumerState.deserialize(self.state.serialize())
        r = restarted.apply_on_restart(self.turn, "overwrite attempt")
        self.assertEqual(r.effect_digest, mod._digest(self.PAYLOAD))

    def test_readback_verifies_retained(self):
        self.state.apply_on_restart(self.turn, self.PAYLOAD)
        r = self.state.get_retained(self.turn)
        result = self.state.readback_for_m06(mod.CONSUMER_ID, self.turn, json.dumps(r.to_dict()))
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["effect_digest"], r.effect_digest)

    def test_readback_consumer_id_arg_mismatch(self):
        self.state.apply_on_restart(self.turn, self.PAYLOAD)
        r = self.state.get_retained(self.turn)
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            self.state.readback_for_m06("wrong_consumer", self.turn, json.dumps(r.to_dict()))
        self.assertEqual(ctx.exception.reason, "CONSUMER_ID_MISMATCH")

    def test_truncated_receipt_fails_closed(self):
        self.state.apply_on_restart(self.turn, self.PAYLOAD)
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            self.state.readback_for_m06(mod.CONSUMER_ID, self.turn, "{trunc")
        self.assertEqual(ctx.exception.reason, "TRUNCATED_RECEIPT")
        self.assertIsNotNone(self.state.get_retained(self.turn))

    def test_schema_invalid_fails_closed(self):
        self.state.apply_on_restart(self.turn, self.PAYLOAD)
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            self.state.readback_for_m06(mod.CONSUMER_ID, self.turn, json.dumps({"consumer_id": mod.CONSUMER_ID}))
        self.assertEqual(ctx.exception.reason, "INVALID_SCHEMA")
        self.assertIsNotNone(self.state.get_retained(self.turn))

    def test_digest_mismatch_preserves_prior(self):
        self.state.apply_on_restart(self.turn, self.PAYLOAD)
        bad = json.dumps({"consumer_id": mod.CONSUMER_ID, "turn_id": self.turn, "effect_digest": "a" * 64})
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            self.state.readback_for_m06(mod.CONSUMER_ID, self.turn, bad)
        self.assertEqual(ctx.exception.reason, "DIGEST_MISMATCH")
        self.assertEqual(self.state.get_retained(self.turn).effect_digest, mod._digest(self.PAYLOAD))

    def test_no_prior_receipt_fails(self):
        candidate = json.dumps({"consumer_id": mod.CONSUMER_ID, "turn_id": "ghost", "effect_digest": "a" * 64})
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            self.state.readback_for_m06(mod.CONSUMER_ID, "ghost", candidate)
        self.assertEqual(ctx.exception.reason, "NO_PRIOR_RECEIPT")

    def test_deserialize_truncated_state_raises(self):
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            mod.ConsumerState.deserialize("{broken")
        self.assertEqual(ctx.exception.reason, "TRUNCATED_STATE")

    def test_deserialize_empty_state_ok(self):
        s = mod.ConsumerState.deserialize("")
        self.assertEqual(s.applied, {})

    def test_deserialize_consumer_block_not_dict(self):
        bad = json.dumps({mod.CONSUMER_ID: "not_a_dict"})
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            mod.ConsumerState.deserialize(bad)
        self.assertEqual(ctx.exception.reason, "INVALID_SCHEMA")

    def test_deserialize_consumer_block_list(self):
        bad = json.dumps({mod.CONSUMER_ID: [1, 2, 3]})
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            mod.ConsumerState.deserialize(bad)
        self.assertEqual(ctx.exception.reason, "INVALID_SCHEMA")

    def test_deserialize_consumer_block_none(self):
        bad = json.dumps({mod.CONSUMER_ID: None})
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            mod.ConsumerState.deserialize(bad)
        self.assertEqual(ctx.exception.reason, "INVALID_SCHEMA")

    def test_deserialize_missing_consumer_key(self):
        bad = json.dumps({"other_key": {}})
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            mod.ConsumerState.deserialize(bad)
        self.assertEqual(ctx.exception.reason, "INVALID_SCHEMA")

    def test_multiple_turns_independent(self):
        r1 = self.state.apply_on_restart("t1", self.PAYLOAD)
        r2 = self.state.apply_on_restart("t2", self.PAYLOAD)
        self.assertEqual(r1.effect_digest, r2.effect_digest)
        self.assertNotEqual(r1.turn_id, r2.turn_id)

    def test_deserialize_receipt_with_missing_field(self):
        inner = {mod.CONSUMER_ID: {"t1": {"consumer_id": mod.CONSUMER_ID}}}
        with self.assertRaises(mod.RollbackRefusal) as ctx:
            mod.ConsumerState.deserialize(json.dumps(inner))
        self.assertEqual(ctx.exception.reason, "INVALID_SCHEMA")


if __name__ == "__main__":
    unittest.main()
