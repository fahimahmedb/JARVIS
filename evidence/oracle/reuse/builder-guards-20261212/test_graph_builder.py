"""Builder tests of the exact native graph and model boundary; other imports mocked."""
import importlib,os,sqlite3,sys,types,unittest,copy
from pathlib import Path
from unittest.mock import Mock,patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
pkg=types.ModuleType("hermes_cli");pkg.__path__=[str(ROOT/"src/hermes_cli")];sys.modules["hermes_cli"]=pkg
def stub(name,**attrs):
    m=types.ModuleType(name);m.__dict__.update(attrs);sys.modules[name]=m;return m
def forbidden(*args,**kwargs):raise AssertionError("unexpected external or DB action")
db=stub("hermes_cli.kanban_db",_canonical_assignee=lambda a:a,_link=forbidden,_append_event=forbidden,_insert_comment=forbidden,write_txn=forbidden,recompute_ready=forbidden)
connect=stub("hermes_cli.kanban_db_connect",connect_closing=Mock(side_effect=forbidden))
stub("hermes_cli.profiles")
stub("hermes_cli.kanban_specify",**{n:forbidden for n in ("_call_aux","_extract_json_blob","_load_triage_task","_task_prompt_fields","_title_body","_profile_author")})
g=importlib.import_module("hermes_cli.kanban_db_graph")
d=importlib.import_module("hermes_cli.kanban_decompose")
def raw(p):return [{"title":"a"},{"title":"b"},{"title":"c","parents":p}]
def route():return d._Routing("orch","fallback",False,[],{"fallback","qa"})
class BuilderGraph(unittest.TestCase):
    def test_strict_parent_shapes(self):
        for p in (False,True,0,1,0.0,"",None,{},(),[False],[True],[0.0],["0"],[None],[{}],[[]]):
            with self.subTest(p=p):
                with self.assertRaises(ValueError):g._validate_children_graph(raw(p))
                children,reason=d._clean_children("fixture",raw(p),route())
                self.assertEqual(children,[]);self.assertTrue(reason)
    def test_indices_and_cycle_rejected_without_opening_db(self):
        for children in (raw([-1]),raw([3]),raw([2]),[{"title":"a","parents":[1]},{"title":"b","parents":[0]}]):
            with self.subTest(children=children):
                result=d._apply_fanout("fixture",{"tasks":children},route(),"builder")
                self.assertFalse(result.ok);self.assertFalse(connect.connect_closing.called)
    def test_nominal_preserves_edges_and_routing(self):
        rows=[{"title":" first ","assignee":"qa"},{"title":"second","parents":[],"assignee":"unknown"},{"title":"third","parents":[1,0,0]}]
        before=copy.deepcopy(rows)
        cleaned,reason=d._clean_children("fixture",rows,route())
        self.assertEqual(reason,"");self.assertEqual(rows,before)
        self.assertEqual([x["parents"] for x in cleaned],[[],[],[1,0,0]])
        self.assertEqual([x["assignee"] for x in cleaned],["qa","fallback","fallback"])
        self.assertEqual(cleaned[0]["title"],"first")
        self.assertIsNone(g._validate_children_graph(cleaned))
        cleaned[2]["parents"].append(1);self.assertEqual(rows,before)
    def test_direct_bad_outer_shape(self):
        for x in (None,False,0,"",{},()):
            with self.subTest(x=x):
                with self.assertRaises(ValueError):g._validate_children_graph(x)
                with self.assertRaises(ValueError):g.decompose_triage_task(None,"fixture",root_assignee=None,children=x)
    def test_direct_invalid_before_transaction(self):
        with self.assertRaises(ValueError):g.decompose_triage_task(None,"fixture",root_assignee=None,children=raw([False]))
    def test_native_validator_is_used_on_raw_input(self):
        rows=raw([0])
        with patch.object(d,"_validate_children_graph",wraps=g._validate_children_graph) as validator:
            cleaned,reason=d._clean_children("fixture",rows,route())
            validator.assert_called_once_with(rows)
            self.assertEqual(reason,"");self.assertEqual(cleaned[2]["parents"],[0])
    def test_nominal_fanout_forwards_dependencies_and_flags(self):
        conn=object()
        import contextlib
        with patch.object(connect,"connect_closing",return_value=contextlib.nullcontext(conn)),patch.object(d,"decompose_triage_task",return_value=["x","y","z"]) as native:
            result=d._apply_fanout("fixture",{"tasks":raw([0,1])},route(),"builder")
        self.assertTrue(result.ok);self.assertEqual(result.child_ids,["x","y","z"])
        args,kw=native.call_args
        self.assertEqual(args,(conn,"fixture"));self.assertEqual(kw["children"][2]["parents"],[0,1])
        self.assertFalse(kw["auto_promote"]);self.assertEqual(kw["root_assignee"],"orch")
if __name__=="__main__":unittest.main(verbosity=2)
