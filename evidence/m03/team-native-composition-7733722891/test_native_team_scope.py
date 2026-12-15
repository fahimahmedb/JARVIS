import copy, hashlib, os, runpy, sqlite3, sys, tempfile, unittest
from contextlib import contextmanager
from pathlib import Path

HERE=Path.cwd()
PINS={'m03_graph_projection.py':'839c9cec298bece06bfb1636105ae2ca9c245239',
      'native_tables.sql':'c76b9e8ea1918f02019d02e7715610b46fcd7d5f',
      'native/hermes_cli/kanban_workflow.py':'8f3ca6badbe5c01bca98f693e0b084ef3deeaf98',
      'test_team_scope.py':'00b26d45fe98ab95b2f373164c8f5e59ae0fd6fb'}
def pin(p):
    a=Path(p).read_bytes();return hashlib.sha1(f'blob {len(a)}\0'.encode()+a).hexdigest()
def check_pins():
    for p,h in PINS.items(): assert pin(p)==h,p
check_pins()
# Reuse fixture initialization only, without invoking any previous test method.
F=runpy.run_path('test_team_scope.py',run_name='fixture_only')
F['check_pins']()
sys.path.insert(0,str(HERE/'native'))
from hermes_cli import kanban_workflow as workflow
assert Path(workflow.__file__).resolve()==(HERE/'native/hermes_cli/kanban_workflow.py').resolve()
assert pin(workflow.__file__)==PINS['native/hermes_cli/kanban_workflow.py']
project=runpy.run_path('m03_graph_projection.py',run_name='graph_only')['project_graph']

@contextmanager
def board(states,links=(),foreign=(),claims=(),runs=(),*,query_only=True,transaction=True):
    with tempfile.TemporaryDirectory(dir=HERE,prefix='fictional-board-') as d:
        p=Path(d)/'fixture.sqlite'
        w=sqlite3.connect(p)
        w.executescript(Path('native_tables.sql').read_text())
        w.executemany('INSERT INTO tasks (id,title,status,created_at,project_id,tenant) VALUES(?,?,?,?,?,?)',
            [(k,k,v,1,'fixture-P','fixture-T') for k,v in states.items()]+list(foreign))
        w.executemany('INSERT INTO task_links(parent_id,child_id) VALUES(?,?)',links)
        for k in claims:
            w.execute('UPDATE tasks SET claim_lock=? WHERE id=?',('fixture-claim',k))
        w.executemany('INSERT INTO task_runs(task_id,status,started_at,ended_at) VALUES(?,?,?,?)',runs)
        w.commit();w.close();before=p.read_bytes()
        ro=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
        if query_only:ro.execute('PRAGMA query_only=ON')
        if transaction:ro.execute('BEGIN')
        try:yield ro
        finally:
            if ro.in_transaction:ro.rollback()
            ro.close()
            assert p.read_bytes()==before, 'fixture bytes changed by reader'
            assert sorted(x.name for x in Path(d).iterdir())==['fixture.sqlite'], 'unexpected sidecar'


def report(conn,**override):
    args=dict(project_id='fixture-P',tenant='fixture-T',scope_attested=True,snapshot_current=True,
              changed=(),impact_fn=F['s'].impact)
    args.update(override);out=project(conn,**args)
    assert out['execution_authorized'] is False
    assert out['verified_completion']=='UNKNOWN' and out['quiescence']=='UNKNOWN'
    return out

def team():
    c=F['config']();f=F['fixture'](c);out=F['call'](c,f)
    assert out['status']=='CONSIDER_TEAM'
    return c,f,out

class NativeSeam(unittest.TestCase):
    def test_nominal_graph_not_authority(self):
        c,f,out=team(); original=copy.deepcopy((c,f))
        with board({'x':'done','a':'ready','b':'ready','z':'todo'},(('x','a'),('a','z'))) as conn:
            g=report(conn)
            self.assertEqual(g['status'],'DEV_GRAPH_ONLY')
            self.assertTrue(g['graph_complete_within_scope'])
            self.assertTrue({'a','b'}<=set(g['not_affected_in_visible_graph']))
            self.assertIsNone(g['remaining_budget']);self.assertIsNone(g['business_value'])
            self.assertEqual(F['call'](c,f),out)
        self.assertEqual((c,f),original)
        print('NOMINAL complete graph; team advisory only; completion/quiescence UNKNOWN',flush=True)
    def test_visible_open_dependency(self):
        c,f,out=team()
        with board({'x':'running','a':'ready','b':'ready','z':'todo'},(('x','a'),('a','z')),claims=('x',)) as conn:
            g=report(conn)
            self.assertEqual(g['status'],'RECONCILE')
            self.assertTrue(g['graph_complete_within_scope'])
            self.assertEqual(g['open_claims'],['x'])
            self.assertEqual(g['dependency_conflicts'],['a'])
            self.assertEqual(g['recheck_lower_bound'],['a','x','z'])
            self.assertEqual(g['not_affected_in_visible_graph'],['b'])
            self.assertEqual(F['call'](c,f),out) # blind local comparison not updated
            d=copy.deepcopy(c);d['work'].pop('a');d['bids'].pop('a');short=(F['TEAM'][1],)
            self.assertEqual(F['call'](d,{**f,'expected_team':short})['status'],'UNKNOWN')
        print('VISIBLE_CLAIM blocked a/x/z, b preserved; stale team proof rejected on re-scope',flush=True)
    def test_foreign_parent_scope(self):
        c,f,out=team()
        for foreign_project,foreign_tenant in [('other-P','fixture-T'),('fixture-P','other-T')]:
            foreign=(('invented-foreign-id','invented-title','done',1,foreign_project,foreign_tenant),)
            with board({'a':'ready','b':'ready','z':'todo'},(('invented-foreign-id','a'),('a','z')),foreign) as conn:
                g=report(conn)
                self.assertEqual(g['status'],'RECONCILE')
                self.assertFalse(g['graph_complete_within_scope'])
                self.assertEqual(g['unresolved_parent_children'],['a'])
                self.assertEqual(g['recheck_lower_bound'],['a','z'])
                self.assertEqual(g['not_affected_in_visible_graph'],[])
                self.assertNotIn('invented-foreign-id',repr(g))
                self.assertNotIn('invented-title',repr(g))
                self.assertEqual(F['call'](c,f),out)
        print('FOREIGN_SCOPE 2/2 redaction and no independent preservation inferred',flush=True)
    def test_invalid_run_and_changed(self):
        with board({'a':'ready','b':'ready','z':'todo'},(('a','z'),),runs=(('a','done',2,1),)) as conn:
            g=report(conn)
            self.assertEqual(g['invalid_run_tasks'],['a'])
            self.assertEqual(g['recheck_lower_bound'],['a','z'])
            self.assertEqual(g['not_affected_in_visible_graph'],['b'])
            h=report(conn,changed=('b',))
            self.assertEqual(h['recheck_lower_bound'],['a','b','z'])
            self.assertEqual(h['not_affected_in_visible_graph'],[])
        print('INVALID_RUN plus explicit change invalidates both team outputs',flush=True)
    def test_status_not_readiness(self):
        c,f,out=team()
        with board({'a':'done','b':'review'}) as conn:
            g=report(conn)
            self.assertEqual(g['status'],'DEV_GRAPH_ONLY')
            self.assertEqual(g['not_affected_in_visible_graph'],['a','b'])
            self.assertEqual(g['native_states'],{'a':'done','b':'review'})
            self.assertNotIn('ready',g['native_states'].values())
            self.assertEqual(F['call'](c,f),out)
        print('STATUS boundary unaffected != ready, done != verified completion',flush=True)
    def test_reader_refusals(self):
        with board({'a':'ready','b':'ready'}) as conn:
            for opts in ({'scope_attested':False},{'snapshot_current':False},{'changed':('not-in-graph',)}):
                self.assertEqual(report(conn,**opts)['status'],'UNKNOWN')
        with board({'a':'not-a-status','b':'ready'}) as conn:
            self.assertEqual(report(conn)['status'],'UNKNOWN')
        with board({'a':'ready','b':'ready'},query_only=False) as conn:
            self.assertEqual(report(conn)['status'],'UNKNOWN')
        with board({'a':'ready','b':'ready'},transaction=False) as conn:
            self.assertEqual(report(conn)['status'],'UNKNOWN')
        print('READER_REFUSALS 6/6',flush=True)

if __name__=='__main__':
    print('PYTHON',sys.version.split()[0],'SQLite',sqlite3.sqlite_version,'PID',os.getpid(),'PINS_PRE',len(PINS)+len(F['PINS']),flush=True)
    result=unittest.main(verbosity=2,exit=False).result
    check_pins();F['check_pins']();print('PINS_POST',len(PINS)+len(F['PINS']),'METHODS',result.testsRun,'OK',result.wasSuccessful(),flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
