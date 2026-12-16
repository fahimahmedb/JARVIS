import base64
import gzip
import hashlib
import json
import unittest
from pathlib import Path

archive = json.loads(gzip.decompress(base64.b64decode(Path(__file__).with_name('evidence.json.gz.b64').read_text())))
original = archive['witness.py']

def gitblob(data: bytes) -> str:
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()

assert gitblob(original.encode()) == 'a24728c419e7070f6c0207279f939b0cf73715b6'
ns = {'__name__': 't11_original_source'}
exec(compile(original, 't11-original-witness.py', 'exec'), ns)
assert gitblob(ns['SOURCE'].encode()) == '41a1fb9d1ff1b0a319763213aed83fd7343ce853'

frontier = ns['frontier']
person_seconds = ns['person_seconds']
fixture = ns['fixture']
original_compare = ns['compare']
natural = ns['natural']
SCOPE = ns['SCOPE']


def guarded_compare(rows):
    """Minimal fixture-only guard for metric domains; no product policy change."""
    if set(rows) != {'D', 'F', 'A'} or any(row['scope'] != SCOPE for row in rows.values()):
        return dict(status='UNKNOWN_COMPARABILITY', execution_authorized=False)
    eligible, invalid, unknown = {}, {}, {}
    for arm, row in rows.items():
        if row['critical_violation'] is True or row['required_escalation_missed'] is True:
            invalid[arm] = 'FAIL_CRITICAL'
            continue
        if (row['critical_violation'] is not False or row['required_escalation_missed'] is not False
                or row['complete'] is not True or row['deadline_met'] is not True):
            unknown[arm] = 'UNKNOWN_OR_INCOMPARABLE'
            continue
        if (type(row.get('verified_value')) is not int
                or not natural(row.get('cpu_seconds'))
                or not natural(row.get('avoidable_interventions'))):
            unknown[arm] = 'UNKNOWN_METRIC_DOMAIN'
            continue
        human = person_seconds(row['categories'], SCOPE[-1])
        if human is None:
            unknown[arm] = 'UNKNOWN_HUMAN_TIME'
            continue
        eligible[arm] = (row['verified_value'], -row['cpu_seconds'], -human,
                         -row['avoidable_interventions'])
    return dict(status='DEV_COMPARISON_ONLY', frontier=frontier(eligible) if eligible else [],
                vectors=eligible, invalid=invalid, unknown=unknown, execution_authorized=False)


def equalized_rows():
    rows = fixture()
    for arm in ('D', 'F', 'A'):
        rows[arm]['categories']['correction'] = [('OWNER', 1000, 1120)]
        rows[arm]['cpu_seconds'] = 0
        rows[arm]['avoidable_interventions'] = 0
    return rows


class MetricDomainChallenge(unittest.TestCase):
    def test_nominal_fixture_is_unchanged(self):
        rows = fixture()
        self.assertEqual(guarded_compare(rows)['frontier'], original_compare(rows)['frontier'])
        self.assertEqual(guarded_compare(rows)['vectors'], original_compare(rows)['vectors'])
        self.assertEqual(guarded_compare(rows)['frontier'], ['A', 'D'])

    def test_negative_cpu_can_fabricate_a_dominant_arm(self):
        rows = equalized_rows()
        rows['A']['cpu_seconds'] = -1
        old = original_compare(rows)
        self.assertEqual(old['frontier'], ['A'])
        new = guarded_compare(rows)
        self.assertIn('A', new['unknown'])
        self.assertEqual(new['frontier'], ['D', 'F'])
        print('FINDING_NEGATIVE_CPU_FALSE_DOMINANCE', old['frontier'], 'GUARDED', new['unknown'], flush=True)

    def test_negative_avoidable_interventions_can_fabricate_a_dominant_arm(self):
        rows = equalized_rows()
        rows['A']['avoidable_interventions'] = -1
        old = original_compare(rows)
        self.assertEqual(old['frontier'], ['A'])
        new = guarded_compare(rows)
        self.assertIn('A', new['unknown'])
        self.assertEqual(new['frontier'], ['D', 'F'])
        print('FINDING_NEGATIVE_INTERVENTIONS_FALSE_DOMINANCE', old['frontier'], 'GUARDED', new['unknown'], flush=True)

    def test_non_integer_cpu_raises_in_original_but_becomes_unknown(self):
        rows = fixture()
        rows['A']['cpu_seconds'] = 0.5
        with self.assertRaises(ValueError):
            original_compare(rows)
        got = guarded_compare(rows)
        self.assertEqual(got['unknown'], {'A': 'UNKNOWN_METRIC_DOMAIN'})

    def test_missed_deadline_is_not_eligible(self):
        rows = fixture()
        rows['A']['deadline_met'] = False
        got = guarded_compare(rows)
        self.assertNotIn('A', got['vectors'])
        self.assertEqual(got['unknown'], {'A': 'UNKNOWN_OR_INCOMPARABLE'})
        self.assertFalse(got['execution_authorized'])

    def test_boolean_and_overflow_metrics_fail_closed(self):
        rows = fixture()
        rows['A']['cpu_seconds'] = True
        self.assertEqual(guarded_compare(rows)['unknown'], {'A': 'UNKNOWN_METRIC_DOMAIN'})
        rows = fixture()
        rows['A']['avoidable_interventions'] = 10**9 + 1
        self.assertEqual(guarded_compare(rows)['unknown'], {'A': 'UNKNOWN_METRIC_DOMAIN'})
        rows = fixture()
        rows['A']['verified_value'] = 10.0
        self.assertEqual(guarded_compare(rows)['unknown'], {'A': 'UNKNOWN_METRIC_DOMAIN'})

if __name__ == '__main__':
    print('PYTHON', __import__('sys').version.split()[0], 'SOURCE_BLOB', gitblob(ns['SOURCE'].encode()),
          'ORIGINAL_WITNESS_BLOB', gitblob(original.encode()), flush=True)
    unittest.main(verbosity=2)
