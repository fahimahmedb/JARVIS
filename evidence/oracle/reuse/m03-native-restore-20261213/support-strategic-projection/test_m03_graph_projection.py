"""SQLite fixture tests; use exact Astra impact excerpt from pinned source."""
import hashlib
import os
from pathlib import Path
import sqlite3
import sys
import unittest
from graphlib import TopologicalSorter
from m03_graph_projection import project_graph


def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


raw = Path(__file__).with_name('impact_excerpt.py').read_bytes()
fnv = 2166136261
for byte in raw:
    fnv = ((fnv ^ byte) * 16777619) & 0xffffffff
assert len(raw) == 763 and fnv == 0x37e34765
exec(compile(raw, 'astra_impact_excerpt', 'exec'))


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.executescript('''
          CREATE TABLE tasks(id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
            project_id TEXT, tenant TEXT, current_run_id INTEGER, claim_lock TEXT, worker_pid INTEGER);
          CREATE TABLE task_runs(id INTEGER PRIMARY KEY, task_id TEXT NOT NULL, status TEXT NOT NULL,
            started_at INTEGER NOT NULL, ended_at INTEGER, claim_lock TEXT, claim_expires INTEGER, worker_pid INTEGER);
          CREATE TABLE task_links(parent_id TEXT NOT NULL, child_id TEXT NOT NULL,
            PRIMARY KEY(parent_id,child_id));
        ''')
        self.conn.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?)', [
            ('A', 'a', 'done', 'p', 't', None, None, None),
            ('B', 'b', 'ready', 'p', 't', None, None, None),
            ('C', 'c', 'todo', 'p', 't', None, None, None),
            ('D', 'd', 'archived', 'p', 't', None, None, None),
            ('SECRET-OTHER-TENANT', 'hidden', 'done', 'p', 'other', None, None, None),
            ('SECRET-OTHER-PROJECT', 'hidden', 'done', 'other', 't', None, None, None),
        ])
        self.conn.executemany('INSERT INTO task_links VALUES(?,?)', [('A','B'),('B','C')])
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def call(self, changed=(), **kw):
        self.conn.execute('PRAGMA query_only=ON')
        self.conn.execute('BEGIN')
        try:
            opts = dict(project_id='p', tenant='t', scope_attested=True,
                        snapshot_current=True, changed=changed, impact_fn=impact)
            opts.update(kw)
            return project_graph(self.conn, **opts)
        finally:
            self.conn.rollback()
            self.conn.execute('PRAGMA query_only=OFF')

    def test_native_scope_and_transitive_invalidation(self):
        before = list(self.conn.iterdump())
        r = self.call(('A',))
        self.assertEqual(r['status'], 'DEV_GRAPH_ONLY')
        self.assertEqual(r['recheck_lower_bound'], ['A','B','C'])
        self.assertEqual(r['not_affected_in_visible_graph'], ['D'])
        self.assertEqual(r['native_states']['A'], 'done')
        self.assertEqual(r['native_states']['D'], 'archived')
        self.assertEqual(r['verified_completion'], 'UNKNOWN')
        self.assertIsNone(r['business_value'])
        self.assertIsNone(r['remaining_budget'])
        self.assertIsNone(r['remaining_duration'])
        self.assertFalse(r['execution_authorized'])
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_missing_and_external_parents_redacted(self):
        self.conn.executemany('INSERT INTO task_links VALUES(?,?)', [
            ('SECRET-OTHER-TENANT','B'), ('SECRET-OTHER-PROJECT','B'), ('MISSING-PRIVATE','D')])
        self.conn.commit()
        r = self.call()
        self.assertEqual(r['status'], 'RECONCILE')
        self.assertEqual(r['unresolved_parent_children'], ['B','D'])
        self.assertEqual(r['recheck_lower_bound'], ['B','C','D'])
        self.assertEqual(r['not_affected_in_visible_graph'], [])
        self.assertNotIn('SECRET', repr(r))
        self.assertNotIn('MISSING-PRIVATE', repr(r))

    def test_unsettled_claim_even_native_done(self):
        self.conn.execute("UPDATE tasks SET claim_lock='DO-NOT-EXPOSE', current_run_id=17 WHERE id='A'")
        self.conn.commit()
        r = self.call()
        self.assertEqual(r['status'], 'RECONCILE')
        self.assertEqual(r['open_claims'], ['A'])
        self.assertEqual(r['recheck_lower_bound'], ['A','B','C'])
        self.assertNotIn('DO-NOT-EXPOSE', repr(r))

    def test_dangling_run_ledger_requires_reconcile(self):
        self.conn.execute("INSERT INTO task_runs VALUES(1,'A','running',100,NULL,'PRIVATE-LOCK',123,456)")
        self.conn.execute("INSERT INTO task_runs VALUES(2,'D','done',100,NULL,NULL,NULL,NULL)")
        self.conn.commit()
        r = self.call()
        self.assertEqual(r['status'], 'RECONCILE')
        self.assertEqual(r['open_claims'], ['A','D'])
        self.assertEqual(r['recheck_lower_bound'], ['A','B','C','D'])
        self.assertNotIn('PRIVATE-LOCK', repr(r))
        self.assertEqual(r['quiescence'], 'UNKNOWN')

    def test_closed_run_retains_metadata_without_proving_quiescence(self):
        self.conn.execute("INSERT INTO task_runs VALUES(1,'A','done',100,123,'PRIVATE-LOCK',NULL,456)")
        self.conn.execute("INSERT INTO task_runs VALUES(2,'SECRET-OTHER-TENANT','running',100,NULL,'SECRET',123,456)")
        self.conn.commit()
        r = self.call()
        self.assertEqual(r['status'], 'DEV_GRAPH_ONLY')
        self.assertEqual(r['open_claims'], [])
        self.assertEqual(r['quiescence'], 'UNKNOWN')
        self.assertNotIn('PRIVATE-LOCK', repr(r))
        self.assertNotIn('SECRET', repr(r))

    def test_missing_native_run_ledger_unknown(self):
        self.conn.execute('DROP TABLE task_runs')
        self.conn.commit()
        self.assertEqual(self.call()['status'], 'UNKNOWN')

    def test_cycle_returns_unknown(self):
        self.conn.execute("INSERT INTO task_links VALUES('C','A')")
        self.conn.commit()
        self.assertEqual(self.call(('A',))['status'], 'UNKNOWN')

    def test_unknown_scope_freshness_or_change(self):
        for kw in (dict(scope_attested=False), dict(snapshot_current=False), dict(project_id='missing')):
            self.assertEqual(self.call(**kw)['status'], 'UNKNOWN')
        self.assertEqual(self.call(('SECRET-OTHER-TENANT',))['status'], 'UNKNOWN')
        self.assertEqual(self.call(('A','A'))['status'], 'UNKNOWN')

    def test_requires_existing_read_only_transaction(self):
        opts = dict(project_id='p',tenant='t',scope_attested=True,snapshot_current=True,
                    changed=(),impact_fn=impact)
        self.assertEqual(project_graph(self.conn,**opts)['status'], 'UNKNOWN')
        self.conn.execute('BEGIN')
        self.assertEqual(project_graph(self.conn,**opts)['status'], 'UNKNOWN')
        self.conn.rollback()

    def test_scope_size_bounded(self):
        self.conn.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?)', [
            (f'X{i}','x','todo','p','t',None,None,None) for i in range(97)])
        self.conn.commit()
        self.assertEqual(self.call()['status'], 'UNKNOWN')

    def test_native_outgoing_cross_scope_not_disclosed(self):
        self.conn.execute("INSERT INTO task_links VALUES('A','SECRET-OTHER-TENANT')")
        self.conn.commit()
        r = self.call(('A',))
        self.assertNotIn('SECRET', repr(r))
        self.assertEqual(r['recheck_lower_bound'], ['A','B','C'])


if __name__ == '__main__':
    print('PRIMARY', os.getpid(), sys.version.split()[0], 'SQLite', sqlite3.sqlite_version,
          'IMPACT_EXCERPT', len(raw), hex(fnv), hashlib.sha256(raw).hexdigest(), flush=True)
    unittest.main(verbosity=2)
