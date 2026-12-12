"""Scoped QA of exact upstream pure workflow and graph modules, not full Hermes."""
from __future__ import annotations
import hashlib,importlib.util,json,os,socket,sqlite3,sys,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PINS={"kanban_workflow":"8f3ca6badbe5c01bca98f693e0b084ef3deeaf98",
      "kanban_db_graph":"e3a1f306c46d076069c4c80334e04b4440aa1d18"}
def load(name):
    p=ROOT/"src"/(name+".py")
    raw=p.read_bytes()
    assert hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()==PINS[name]
    spec=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m
    spec.loader.exec_module(m);return m
def sandbox_canary():
    # Known nonsecret source file: opening should fail, no content is read.
    try:
        f=open("/Users/user/JARVIS-pilot-20261212/MANDAT.md","rb")
    except PermissionError:
        print("PASS_HOST_HOME_READ_DENIED")
    else:
        f.close();raise RuntimeError("BLOCK_HOST_HOME_READ_ALLOWED")
    s=socket.socket()
    try:
        try:s.bind(("127.0.0.1",0))
        except PermissionError:print("PASS_SOCKET_BIND_DENIED")
        else:raise RuntimeError("BLOCK_SOCKET_BIND_ALLOWED")
    finally:s.close()
    assert set(os.environ)<= {"HOME","PATH","LC_ALL","PYTHONDONTWRITEBYTECODE","__CF_USER_TEXT_ENCODING","TMPDIR","PWD"},sorted(os.environ)
    assert os.environ["HOME"]==str(ROOT/"home")
    print("PASS_CLEAN_ENV")
if __name__=="__main__":
    sandbox_canary()
wf=load("kanban_workflow")
g=load("kanban_db_graph")

class GraphQA(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.c.row_factory=sqlite3.Row
        self.c.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,tenant TEXT)")
        self.c.executemany("INSERT INTO tasks VALUES(?,?,?)",[("a","done","tenant-a"),("b","ready","tenant-b"),("c","done","tenant-c"),("d","archived",None)])
    def tearDown(self):self.c.close()
    def state(self,p=(),initial="ready",triage=False,tenant=None):
        return g.initial_task_state(self.c,p,initial,triage,tenant)
    def test_workflow_columns_archive(self):
        self.assertEqual(wf.DEFAULT_WORKFLOW.keys(),("triage","todo","scheduled","ready","running","blocked","review","done"))
        self.assertNotIn("archived",wf.DEFAULT_WORKFLOW.keys())
        self.assertIn("archived",wf.DEFAULT_STATUSES)
        for src in wf.DEFAULT_STATUSES:
            self.assertFalse(wf.DEFAULT_WORKFLOW.can_move(src,src))
            self.assertFalse(wf.DEFAULT_WORKFLOW.can_move(src,"running"))
        for args in (("bad","ready"),("ready","bad")):
            with self.assertRaises(ValueError):wf.DEFAULT_WORKFLOW.can_move(*args)
        self.assertFalse(wf.DEFAULT_WORKFLOW.column("running").drag_target)
        self.assertFalse(wf.DEFAULT_WORKFLOW.column("review").drag_target)
        self.assertFalse(wf.DEFAULT_WORKFLOW.column("scheduled").drag_target)
    def test_dag(self):
        self.assertIsNone(g._validate_children_graph([{"title":"root"},{"title":"child","parents":[0]},{"title":"next","parents":[0,1]}]))
    def test_reject_cycle_self_outofrange_invalid(self):
        for children in (
            [{"title":"a","parents":[1]},{"title":"b","parents":[0]}],
            [{"title":"a","parents":[0]}],
            [{"title":"a","parents":[1]}],
            [{"title":"a","parents":[-1]}],
            [{"title":"a","parents":["0"]}],
            [{"title":"a","parents":"invalid"}],
            [{"title":" "}],[None],
        ):
            with self.subTest(children=children),self.assertRaises(ValueError):g._validate_children_graph(children)
    def test_wait_for_all_done(self):
        self.assertEqual(self.state(("a","b")),("todo","tenant-a"))
        self.assertEqual(self.state(("a","d")),("todo","tenant-a"))
        self.assertEqual(self.state(("a","c")),("ready","tenant-a"))
        self.assertEqual(self.state(),("ready",None))
        self.c.execute("UPDATE tasks SET status='done' WHERE id='b'")
        self.assertEqual(self.state(("a","b")),("ready","tenant-a"))
    def test_parked_and_triage(self):
        self.assertEqual(self.state(("b",),initial="blocked"),("blocked","tenant-b"))
        self.assertEqual(self.state(("a",),triage=True),("triage","tenant-a"))
        self.assertEqual(self.state(("b",),triage=True),("triage","tenant-b"))
        for kw in ({},{"initial":"blocked"},{"triage":True}):
            with self.assertRaises(ValueError):self.state(("missing",),**kw)
    def test_tenant_order_and_override(self):
        self.assertEqual(self.state(("c","a")),("ready","tenant-c"))
        self.assertEqual(self.state(("c","a"),tenant="explicit"),("ready","explicit"))
    def test_manual_move_is_not_completion_proof(self):
        self.assertTrue(wf.DEFAULT_WORKFLOW.can_move("ready","done"))
        print("OBS_MANUAL_READY_DONE_ALLOWED: workflow alone is not proof gate")
    def test_strict_parent_index_contract(self):
        # QA boundary for model-supplied JSON: bool is not an integer index.
        for parents in ([False], [True],0,False,""):
            children=[{"title":"a"},{"title":"b"},{"title":"c","parents":parents}]
            with self.subTest(parents=parents),self.assertRaises(ValueError):
                g._validate_children_graph(children)

if __name__=="__main__":unittest.main(verbosity=2)
