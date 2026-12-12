"""Create a new isolated synthetic Git workspace; no real project or network."""
from pathlib import Path
import hashlib,json,subprocess,sys,uuid
ROOT=Path(__file__).resolve().parents[1]
base=ROOT/"var"
base.mkdir(mode=0o700,exist_ok=True)
if base.is_symlink(): raise SystemExit("BLOCK var symlink")
name="synthetic-demo-"+uuid.uuid4().hex[:8]
root=base/name
root.mkdir(mode=0o700)
(root/"cache").mkdir(); (root/"repos").mkdir()
catalog=[]
for project,content in [("synthetic-research","Hypothese documentaire.\nStatut DESIGN_ONLY.\n"),("synthetic-training","Recueillir les exigences.\nVerifier la preuve.\n")]:
    repo=root/"repos"/project
    repo.mkdir()
    def git(*args):
        return subprocess.check_output(["git","-c","user.name=Demo Fixture","-c","user.email=demo@local.invalid",*args],cwd=repo,text=True).strip()
    git("init","-q","-b","main")
    data=content.encode(); h=hashlib.sha256(data).hexdigest()
    (repo/"source.txt").write_bytes(data)
    common={"name":"source.txt","source_sha":h,"capability":"local"}
    tasks=[dict(common,op="line_count",expected=2,label="Verifier le nombre de lignes",priority=10),
           dict(common,op="sha256",expected=h,label="Verifier le hash",priority=5)]
    (repo/"jarvis.json").write_text(json.dumps({"project":project,"tasks":tasks}))
    git("add","-A");git("commit","-qm","Synthetic canonical work")
    catalog.append({"project":project,"repo":project})
(root/"catalog.json").write_text(json.dumps({"projects":catalog}))
print(name)
