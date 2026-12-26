import hashlib
import unittest

from tools.m01_mission_timing import ROOT, summarize

SHORT = 'NO_TOOL_WIRE_RESPONSE 200 0.123 usage {"prompt_tokens":64}'
OLD = 'DEV_WIRE_RESPONSE 1 200 0.1 {}'


def archive(lines=(), *, placement='hermes_dev', partial=False):
    out = []
    t = 0

    def phase(name, event):
        nonlocal t
        t += 1_000_000_000
        out.append(f'M02_PHASE {name} {event} wall_ns {t} monotonic_ns {t}')

    for root in ROOT:
        phase(root, 'START')
        if placement == root:
            out.extend(lines)
        if root == 'transient_execution':
            out.append('Running as unit: jarvis-m02-model-fixture.service; invocation ID: ' + '1'*32)
            phase('model_child', 'START')
            if placement == 'model_child':
                out.extend(lines)
            phase('hermes_dev', 'START')
            if placement == 'hermes_dev':
                out.extend(lines)
            if not partial:
                phase('hermes_dev', 'END')
                phase('model_child', 'END')
        if root == 'cleanup':
            out.append('PASS_OWN_TRANSIENT_CLEANUP')
        phase(root, 'FAIL' if partial and root == 'transient_execution' else 'END')
    out.append('M02_MODEL_ROUTE_EXIT ' + ('41' if partial else '0'))
    return ('\n'.join(out) + '\n').encode()


class ShortWireTimingTests(unittest.TestCase):
    def test_short_wall_observed_native_durations_unknown(self):
        for usage in ('null', '{"prompt_tokens":64}', '{"completion_tokens":999}'):
            with self.subTest(usage=usage):
                x = summarize(archive(['NO_TOOL_WIRE_RESPONSE 200 0.123 usage '+usage]))
                self.assertEqual(x['http_wall_s'], .123)
                self.assertEqual(x['requests'], [dict(index=1, http_status=200, wall_s=.123,
                                                       native=None, wire_kind='short_canary')])
                self.assertIsNone(x['native_totals'])
                self.assertFalse(x['qualified'])

    def test_short_wire_outside_hermes_refused(self):
        for where in (*ROOT, 'model_child'):
            with self.subTest(where=where), self.assertRaises(ValueError):
                summarize(archive([SHORT], placement=where))

    def test_malformed_or_conflicting_markers_refused(self):
        for lines in ([SHORT, SHORT], [SHORT, OLD], [OLD, SHORT],
                      ['NO_TOOL_WIRE_RESPONSE'],
                      ['NO_TOOL_WIRE_RESPONSE 201 0.123 usage null'],
                      ['NO_TOOL_WIRE_RESPONSE 200 invalid usage null'],
                      ['NO_TOOL_WIRE_RESPONSE 200 0.123 usage {'],
                      ['NO_TOOL_WIRE_RESPONSE 200 0.123 usage {"x":1,"x":2}'],
                      ['NO_TOOL_WIRE_RESPONSE 200 0.123 usage NaN']):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                summarize(archive(lines))

    def test_elapsed_bounded_by_hermes_not_just_model_child(self):
        with self.assertRaisesRegex(ValueError, 'HTTP time exceeds Hermes phase'):
            summarize(archive([SHORT.replace('0.123', '1.5')]))
        x = summarize(archive([SHORT.replace('0.123', '1.001')]))
        self.assertAlmostEqual(x['http_wall_s'], 1.001)

    def test_partial_parent_abort_keeps_aggregate_unknown(self):
        raw = archive([SHORT], partial=True)
        pin = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        x = summarize(raw, pin, allow_partial_failed=True)
        self.assertEqual(x['status'], 'PARTIAL_FAILED_ARCHIVE')
        self.assertIsNone(x['http_wall_s'])
        self.assertIsNone(x['native_totals'])
        self.assertEqual(x['requests'][0]['wall_s'], .123)
        self.assertEqual(x['phases']['hermes_dev']['terminal'], 'UNKNOWN')
        self.assertFalse(x['qualified'])

    def test_legacy_and_no_wire_unchanged(self):
        x = summarize(archive([OLD]))
        self.assertEqual(x['requests'], [dict(index=1,http_status=200,wall_s=.1,native=None)])
        self.assertIsNone(summarize(archive())['http_wall_s'])

    def test_partial_short_wire_bounded_by_observed_hermes_window(self):
        for duration in ('1.003', '2.5'):
            raw = archive([SHORT.replace('0.123', duration)], partial=True)
            pin = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
            with self.subTest(duration=duration), self.assertRaisesRegex(ValueError, 'HTTP time exceeds observed Hermes window'):
                summarize(raw, pin, allow_partial_failed=True)
        for duration in ('0.0', '1.001', '1.002'):
            raw = archive([SHORT.replace('0.123', duration)], partial=True)
            pin = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
            with self.subTest(duration=duration):
                x = summarize(raw, pin, allow_partial_failed=True)
                self.assertEqual(x['requests'][0]['wall_s'], float(duration))
                self.assertIsNone(x['http_wall_s'])
                self.assertIsNone(x['native_totals'])
                for name in ('hermes_dev', 'model_child'):
                    self.assertIsNone(x['phases'][name]['duration_s'])
                    self.assertIsNone(x['phases'][name]['end_ns'])
                    self.assertEqual(x['phases'][name]['terminal'], 'UNKNOWN')
                self.assertFalse(x['qualified'])

    def test_partial_legacy_wire_keeps_parent_bound(self):
        raw = archive([OLD.replace('0.1', '2.5')], partial=True)
        pin = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        x = summarize(raw, pin, allow_partial_failed=True)
        self.assertEqual(x['requests'][0]['wall_s'], 2.5)
        self.assertIsNone(x['http_wall_s'])
