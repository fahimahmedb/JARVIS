"""Replay the exact QA methods, adapting setup/reset to the native migrated schema."""
from pathlib import Path
import ast,json,sqlite3,tempfile,unittest
from unittest.mock import patch
from test_store_builder import ROOT,db,kbc,store,open_db,migrate
source=(ROOT/"qa/05_store_qa.py").read_text()
tree=ast.parse(source)
names={"REPO","PR","OTHER","RECEIPT","BAD"}
nodes=[n for n in tree.body if
    (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets))
    or (isinstance(n,ast.ClassDef) and n.name=="StoreQA")
    or (isinstance(n,ast.FunctionDef) and n.name=="event")]
assert len(nodes)==7,len(nodes)
ns={"__name__":"qa_store_replay","ROOT":ROOT,"json":json,"sqlite3":sqlite3,"tempfile":tempfile,"unittest":unittest,"Path":Path,"patch":patch,"store":store,"write_txn":kbc.write_txn}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(ROOT/"qa/05_store_qa.py"),"exec"),ns)
class AdaptedStoreQA(ns["StoreQA"]):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT)
        path=Path(self.temp.name)/"fixture.sqlite"
        self.c=open_db(path);self.c.executescript(db.SCHEMA_SQL);migrate(self.c)
        self.other=open_db(path)
        # Preserve QA's event fixture interface and original assertions.
        self.c.execute("CREATE TABLE events(task_id TEXT,kind TEXT,receipt TEXT,run_id INTEGER)")
        p=patch.object(db,"_append_event",ns["event"]);p.start();self.addCleanup(p.stop)
        self.reset()
    def reset(self,status="ready",contract=ns["REPO"]):
        self.c.execute("DELETE FROM events");self.c.execute("DELETE FROM tasks")
        self.c.execute("INSERT INTO tasks(id,current_run_id,status,completion_contract,assignee,last_failure_error,title,created_at) VALUES('t',7,?,?,?,NULL,'fixture',1)",(status,contract,"qa"))
if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AdaptedStoreQA))
    raise SystemExit(not result.wasSuccessful())
