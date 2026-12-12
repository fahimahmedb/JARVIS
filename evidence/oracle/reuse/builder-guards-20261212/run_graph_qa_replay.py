from pathlib import Path
import unittest,hashlib
ROOT=Path(__file__).resolve().parents[1]
source=(ROOT/"qa/03_graph_qa.py").read_text()
source=source.replace('ROOT=Path(__file__).resolve().parent','ROOT=Path(__file__).resolve().parents[1]')
source=source.replace('ROOT/"src"/(name+".py")','ROOT/"src/hermes_cli"/(name+".py")')
p=ROOT/"src/hermes_cli/kanban_db_graph.py";b=p.read_bytes()
source=source.replace("e3a1f306c46d076069c4c80334e04b4440aa1d18",hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest())
ns={"__name__":"qa_replay","__file__":__file__}
exec(compile(source,str(ROOT/"qa/03_graph_qa.py"),"exec"),ns)
suite=unittest.defaultTestLoader.loadTestsFromTestCase(ns["GraphQA"])
result=unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
