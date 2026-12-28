"""Tests for M03->M04 scoped tool result epoch handoff continuity gate."""
import sys, unittest, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_m04_scoped_tool_result_epoch_handoff_gate import (
    LeaseFence, ScopedToolResult, ContinuityReceipt, HandoffRefusal,
    emit_scoped_tool_result, consume_scoped_tool_result, _allocate_residual,
    handoff_m03_to_m04, validate_m03_turn_shape, validate_m04_phase_shape,
    _canonical_json,
)


def _turn(epoch=1):
    return {'conversation_id': 'a' * 32, 'idempotency_key': 'b' * 32, 'epoch': epoch,
            'request': {}, 'schema': 'turn-v1'}


def _fence(epoch=1, fid='f0'):
    return LeaseFence(fence_id=fid, epoch=epoch, lease_token='t0')


def _result(epoch=1, fid='f0', total=10, weights=None, payload=None):
    if weights is None:
        weights = [1, 1, 1]
    return ScopedToolResult(conversation_id='a' * 32, idempotency_key='b' * 32, epoch=epoch,
                            lease_fence=_fence(epoch, fid), payload=payload or {},
                            total_minor_units=total, phase_weights=weights)


class TestEmit(unittest.TestCase):
    def test_nominal(self):
        r = emit_scoped_tool_result(_turn(), _fence(), {'x': 1}, 9, [1, 1, 1])
        self.assertEqual(r.epoch, 1)
        self.assertEqual(r.lease_fence.fence_id, 'f0')

    def test_epoch_mismatch_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(epoch=2), _fence(epoch=1), {}, 5, [1])
        self.assertEqual(ctx.exception.reason, 'EPOCH_MISMATCH')

    def test_bool_epoch_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result({'conversation_id': 'a'*32, 'idempotency_key': 'b'*32,
                                     'epoch': True, 'request': {}, 'schema': 'x'}, _fence(epoch=1), {}, 1, [1])
        self.assertEqual(ctx.exception.reason, 'INVALID_EPOCH')

    def test_negative_epoch_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result({'conversation_id': 'a'*32, 'idempotency_key': 'b'*32,
                                     'epoch': -1, 'request': {}, 'schema': 'x'}, _fence(epoch=0), {}, 1, [1])
        self.assertEqual(ctx.exception.reason, 'INVALID_EPOCH')

    def test_negative_units_raises(self):
        with self.assertRaises(HandoffRefusal):
            emit_scoped_tool_result(_turn(), _fence(), {}, -1, [1])

    def test_bool_units_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(), _fence(), {}, True, [1])
        self.assertEqual(ctx.exception.reason, 'INVALID_UNITS')

    def test_bool_weight_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(), _fence(), {}, 5, [True])
        self.assertEqual(ctx.exception.reason, 'INVALID_WEIGHT')

    def test_negative_weight_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(), _fence(), {}, 5, [-1])
        self.assertEqual(ctx.exception.reason, 'INVALID_WEIGHT')

    def test_string_weight_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(), _fence(), {}, 5, ['x'])
        self.assertEqual(ctx.exception.reason, 'INVALID_WEIGHT')

    def test_zero_weight_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(), _fence(), {}, 5, [0])
        self.assertEqual(ctx.exception.reason, 'INVALID_WEIGHT')

    def test_missing_field_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result({'conversation_id': 'a'*32}, _fence(), {}, 1, [1])
        self.assertEqual(ctx.exception.reason, 'INVALID_TURN')

    def test_non_dict_payload_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(), _fence(), 'nope', 5, [1])
        self.assertEqual(ctx.exception.reason, 'INVALID_PAYLOAD')

    def test_invalid_fence_type_raises(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            emit_scoped_tool_result(_turn(), "not_a_fence", {}, 5, [1])
        self.assertEqual(ctx.exception.reason, 'INVALID_FENCE')


class TestConsume(unittest.TestCase):
    def test_nominal_receipt(self):
        r = _result()
        receipt = consume_scoped_tool_result(r, 1, 'f0')
        self.assertIsInstance(receipt, ContinuityReceipt)
        self.assertEqual(receipt.fence_id, 'f0')
        self.assertEqual(sum(a[1] for a in receipt.allocations), 10)

    def test_missing_receipt(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(None, 1, 'f0')
        self.assertEqual(ctx.exception.reason, 'MISSING_RECEIPT')

    def test_stale_fence_refused(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(_result(), 1, 'wrong')
        self.assertEqual(ctx.exception.reason, 'STALE_FENCE')

    def test_epoch_mismatch_refused(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(_result(epoch=1), 99, 'f0')
        self.assertEqual(ctx.exception.reason, 'EPOCH_MISMATCH')

    def test_fence_epoch_drift_refused(self):
        r = _result(epoch=5)
        r.lease_fence = LeaseFence(fence_id='f0', epoch=3, lease_token='t0')
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(r, 5, 'f0')
        self.assertEqual(ctx.exception.reason, 'FENCE_EPOCH_DRIFT')

    def test_forged_negative_units_refused(self):
        r = _result(total=0)
        r.total_minor_units = -5
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(r, 1, 'f0')
        self.assertEqual(ctx.exception.reason, 'INVALID_UNITS')

    def test_bool_expected_epoch_refused(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(_result(), True, 'f0')
        self.assertEqual(ctx.exception.reason, 'INVALID_EPOCH')

    def test_empty_expected_fence_id_refused(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(_result(), 1, '')
        self.assertEqual(ctx.exception.reason, 'INVALID_FENCE')

    def test_int_expected_fence_id_refused(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(_result(), 1, 42)
        self.assertEqual(ctx.exception.reason, 'INVALID_FENCE')

    def test_fingerprint_binds_payload(self):
        r1 = _result(payload={'a': 1})
        r2 = _result(payload={'a': 2})
        fp1 = consume_scoped_tool_result(r1, 1, 'f0').fingerprint
        fp2 = consume_scoped_tool_result(r2, 1, 'f0').fingerprint
        self.assertNotEqual(fp1, fp2)

    def test_deterministic_fingerprint(self):
        r = _result()
        self.assertEqual(consume_scoped_tool_result(r, 1, 'f0').fingerprint,
                         consume_scoped_tool_result(r, 1, 'f0').fingerprint)

    def test_boundary_zero_units(self):
        receipt = consume_scoped_tool_result(_result(total=0), 1, 'f0')
        self.assertEqual(receipt.residual, 0)

    def test_boundary_single_phase(self):
        receipt = consume_scoped_tool_result(_result(total=7, weights=[1]), 1, 'f0')
        self.assertEqual(receipt.allocations[0][1], 7)

    def test_non_serializable_payload_refused(self):
        r = _result(payload={'bad': object()})
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(r, 1, 'f0')
        self.assertEqual(ctx.exception.reason, 'INVALID_PAYLOAD')


class TestAllocate(unittest.TestCase):
    def test_largest_remainder(self):
        allocs = _allocate_residual(10, [1, 1, 1])
        self.assertEqual(sum(a[1] for a in allocs), 10)
        self.assertEqual(len(allocs), 3)

    def test_all_zero_weights_raises(self):
        with self.assertRaises(HandoffRefusal):
            _allocate_residual(5, [0, 0])

    def test_negative_weight_raises(self):
        with self.assertRaises(HandoffRefusal):
            _allocate_residual(5, [-1, 2])

    def test_bool_weight_raises(self):
        with self.assertRaises(HandoffRefusal):
            _allocate_residual(5, [True, False])

    def test_invariant_sum_equals_total(self):
        for total, weights in [(7, [1, 2, 3]), (100, [1, 1]), (3, [1, 1, 1])]:
            allocs = _allocate_residual(total, weights)
            self.assertEqual(sum(a[1] for a in allocs), total)


class TestHandoffWiring(unittest.TestCase):
    def test_full_handoff(self):
        turn = _turn(epoch=3)
        fence = _fence(epoch=3, fid='lease-99')
        receipt = handoff_m03_to_m04(turn, fence, {'reason': 'crash'}, 100, [2, 3, 5])
        self.assertEqual(receipt.epoch, 3)
        self.assertEqual(receipt.fence_id, 'lease-99')
        self.assertEqual(sum(a[1] for a in receipt.allocations), 100)

    def test_handoff_stale_fence_fails_closed(self):
        turn = _turn(epoch=2)
        fence = _fence(epoch=2, fid='f-old')
        result = emit_scoped_tool_result(turn, fence, {}, 5, [1])
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(result, 2, 'f-new')
        self.assertEqual(ctx.exception.reason, 'STALE_FENCE')

    def test_handoff_missing_result_fails_closed(self):
        with self.assertRaises(HandoffRefusal) as ctx:
            consume_scoped_tool_result(None, 1, 'f0')
        self.assertEqual(ctx.exception.reason, 'MISSING_RECEIPT')


class TestValidateShapes(unittest.TestCase):
    def test_validate_m03_turn_shape_valid(self):
        self.assertTrue(validate_m03_turn_shape(_turn()))

    def test_validate_m03_turn_shape_invalid(self):
        self.assertFalse(validate_m03_turn_shape({'epoch': 1}))
        self.assertFalse(validate_m03_turn_shape(None))

    def test_validate_m04_phase_shape_valid(self):
        self.assertTrue(validate_m04_phase_shape('p1', 1.5))
        self.assertTrue(validate_m04_phase_shape('p1', 3))

    def test_validate_m04_phase_shape_invalid(self):
        self.assertFalse(validate_m04_phase_shape('', 1))
        self.assertFalse(validate_m04_phase_shape('p1', True))
        self.assertFalse(validate_m04_phase_shape('p1', -1))

    def test_canonical_json_rejects_nan(self):
        import math
        with self.assertRaises(HandoffRefusal) as ctx:
            _canonical_json({'x': float('nan')})
        self.assertEqual(ctx.exception.reason, 'INVALID_PAYLOAD')


if __name__ == '__main__':
    unittest.main()
