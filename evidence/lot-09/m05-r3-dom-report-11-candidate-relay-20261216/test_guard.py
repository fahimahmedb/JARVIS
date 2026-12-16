"""Synthetic report gate only. No native test or stage is executed."""
import copy
import hashlib
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
FILE = '/synthetic/workspace/apps/desktop/src/app/shell/m05-consultation-view.test.tsx'


def load(name, pin):
    data = (ROOT / name).read_bytes()
    actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
    if actual != pin:
        raise ValueError(f'fragment identity mismatch: {name}')
    ns = {}
    exec(compile(data, name, 'exec'), ns)
    return ns['DOM_TITLES'], ns['dom_report_ok']


OLD, old_ok = load('historical_guard.py', '41778bfca9af2c467028b92474080b5a47823b9b')
NEW, new_ok = load('candidate_guard.py', 'fedbc2251e7bdfb01aacb6624ddcc4b3edfb9d5c')


def report(titles):
    return {'success': True, 'numTotalTests': len(titles), 'numPassedTests': len(titles),
            'numFailedTests': 0, 'numPendingTests': 0, 'numTodoTests': 0,
            'testResults': [{'name': FILE, 'status': 'passed',
                             'assertionResults': [{'title': t, 'status': 'passed'} for t in sorted(titles)]}]}


class ReportGate(unittest.TestCase):
    def test_exact_title_contract(self):
        self.assertEqual(len(OLD), 8)
        self.assertEqual(len(NEW), 11)
        self.assertEqual(NEW - OLD, {
            'keeps the summary but hides raw detail when a search has an unrecognized evaluator-only field',
            'keeps the summary but hides raw detail when a match has an unrecognized evaluator-only field',
            'distinguishes the browser network hint from actual source availability',
        })
        self.assertTrue(OLD < NEW)

    def test_historical_accepts_original_eight(self):
        self.assertTrue(old_ok(report(OLD), FILE))

    def test_red_historical_rejects_all_eleven(self):
        self.assertFalse(old_ok(report(NEW), FILE))

    def test_green_candidate_accepts_exact_eleven(self):
        self.assertTrue(new_ok(report(NEW), FILE))

    def test_candidate_rejects_historical_eight(self):
        self.assertFalse(new_ok(report(OLD), FILE))

    def test_duplicate_title_at_correct_count(self):
        r = report(NEW)
        cases = r['testResults'][0]['assertionResults']
        cases[1] = copy.deepcopy(cases[0])
        self.assertFalse(new_ok(r, FILE))

    def test_replaced_title_at_correct_count(self):
        r = report(NEW)
        r['testResults'][0]['assertionResults'][0]['title'] = 'SYNTHETIC UNKNOWN CASE'
        self.assertFalse(new_ok(r, FILE))

    def test_wrong_file(self):
        r = report(NEW)
        r['testResults'][0]['name'] = '/synthetic/wrong.test.tsx'
        self.assertFalse(new_ok(r, FILE))

    def test_extra_file(self):
        r = report(NEW)
        r['testResults'].append(copy.deepcopy(r['testResults'][0]))
        self.assertFalse(new_ok(r, FILE))

    def test_nonpassed_case_and_suite(self):
        for status in ('failed', 'pending', 'todo', 'skipped'):
            with self.subTest(status=status):
                r = report(NEW)
                r['testResults'][0]['assertionResults'][0]['status'] = status
                self.assertFalse(new_ok(r, FILE))
                r = report(NEW)
                r['testResults'][0]['status'] = status
                self.assertFalse(new_ok(r, FILE))

    def test_bad_summary_counts_and_types(self):
        for key, value in (('numTotalTests', 10), ('numPassedTests', 10),
                           ('numFailedTests', 1), ('numPendingTests', 1), ('numTodoTests', 1),
                           ('numFailedTests', False), ('numPassedTests', 11.0), ('numTotalTests', '11')):
            with self.subTest(key=key, value=value):
                r = report(NEW)
                r[key] = value
                self.assertFalse(new_ok(r, FILE))

    def test_missing_and_malformed_fields(self):
        for key in ('success', 'numTotalTests', 'numPassedTests', 'testResults'):
            with self.subTest(key=key):
                r = report(NEW)
                del r[key]
                self.assertFalse(new_ok(r, FILE))
        self.assertFalse(new_ok(None, FILE))
        r = report(NEW)
        r['success'] = 1
        self.assertFalse(new_ok(r, FILE))
        r = report(NEW)
        r['testResults'][0]['assertionResults'].pop()
        self.assertFalse(new_ok(r, FILE))


if __name__ == '__main__':
    unittest.main(verbosity=2)
