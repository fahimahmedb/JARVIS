import os,sys,json,hashlib,zipapp,shutil,subprocess,stat
from pathlib import Path
root=Path("/private/tmp/jarvis-m04-owner-a5jqgvmb")
s=root.lstat()
assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid()==501 and stat.S_IMODE(s.st_mode)==0o700
assert "M04_OWNER_EXIT 0" in (root/"test.log").read_text()
os.umask(0o077)
build=root/"app-source";build.mkdir()
shutil.copytree(root/"jarvis",build/"jarvis")
stage=root/"bundle";stage.mkdir()
zipapp.create_archive(build,stage/"jarvis-m04.pyz",main="jarvis.owner_document:main",compressed=True)
shutil.copytree(root/"capture",stage/"capture")
meta=json.loads((stage/"capture/github-real-meta.json").read_text())
assert meta["initial"]["object"]["sha"]==meta["final"]["object"]["sha"]=="1f2c3e1842a3dd9adfffc95ce0e82381d212f99f"
grants=meta["grants"]
assert [g["path"] for g in grants]==["ETAT.md","ROADMAP.md"]
launcher='''#!/bin/sh
set -eu
d=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
exec /usr/local/bin/python3 -I -B "$d/jarvis-m04.pyz" --capture "$d/capture" --commit 1f2c3e1842a3dd9adfffc95ce0e82381d212f99f --source ETAT.md=7f9b7dfedfe39479622143efe87927f5a446bb4d --source ROADMAP.md=5da501120238efb57ae48c649acac61bd8f2250c "$@"
'''
(stage/"lire").write_text(launcher)
(stage/"lire").chmod(0o700)
readme="""JARVIS M04 — pilote documentaire manuel OWNER
Code: 3cc339096350f56e2229bfb5f2a063428571bb2c
Capture historique: 1f2c3e1842a3dd9adfffc95ce0e82381d212f99f (ref avant/après identique pendant collecte).
Sources: ETAT.md et ROADMAP.md. Ces fichiers restent privés sur votre Mac.
Depuis Terminal: glisser le fichier lire dans Terminal, puis ajouter --find "M04" --limit 3.
Sans --find: inventaire complet. Jusqu'à 4 recherches littérales sensibles à la casse.
Les résultats indiquent les derniers numéros de ligne correspondants, pas des conclusions.
Aucune mise à jour automatique, aucun modèle, aucun service, aucun réseau ni credential.
Ne pas confondre avec l'état distant actuel, ni une recette M04. Pour un instantané plus récent,
utiliser une nouvelle capture vérifiée; ne pas mélanger les versions.
Retrait: supprimer uniquement ce dossier pilote. Ne pas modifier le dépôt ni ses permissions.
"""
(stage/"LISEZ-MOI.txt").write_text(readme)
query=["--find","M04 — DEV lecteur","--find","BLOCK_REAL_M04_ADMISSION","--limit","2"]
env={"PATH":os.defpath,"HOME":str(root/"home"),"TMPDIR":str(root/"scratch"),"LANG":"C.UTF-8"}
p=subprocess.run([str(stage/"lire"),*query],env=env,capture_output=True,timeout=20)
print("M04_PACKAGE_STAGE_EXIT",p.returncode,flush=True)
if p.returncode: print(p.stderr.decode(errors="replace"));sys.exit(1)
report=json.loads(p.stdout)
assert report["status"]=="OWNER_DOCUMENT_INSPECTION_ONLY"
assert report["mode"]=="HISTORICAL_CAPTURE_ONLY" and report["commit"]=="1f2c3e1842a3dd9adfffc95ce0e82381d212f99f"
assert report["total_bytes"]==sum(g["size"] for g in grants)
assert all(x["coverage"]=="COMPLETE_VERIFIED" for x in report["sources"])
assert report["sources"][0]["search"][0]["matching_lines"]>=1
(stage/"rapport-exemple.json").write_bytes(p.stdout)
def sha256(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest={str(f.relative_to(stage)):sha256(f) for f in sorted(stage.rglob("*")) if f.is_file()}
(stage/"SHA256.json").write_text(json.dumps(manifest,indent=2)+"\n")
dest=Path.home()/"Downloads"/"JARVIS-M04-pilote-1f2c3e18"
assert dest.parent.is_dir() and not dest.parent.is_symlink() and dest.parent.stat().st_uid==os.getuid()
dest.mkdir(mode=0o700)
try:
 for f in stage.iterdir():
  if f.is_dir():shutil.copytree(f,dest/f.name)
  else:shutil.copy2(f,dest/f.name)
 for rel,expected in manifest.items():assert sha256(dest/rel)==expected,rel
 result=subprocess.run([str(dest/"lire"),*query],env=env,capture_output=True,timeout=20)
 assert result.returncode==0 and result.stdout==p.stdout
 assert stat.S_IMODE(dest.stat().st_mode)==0o700
 print("M04_OWNER_DELIVERED_PATH",dest,flush=True)
 print("M04_OWNER_INSTALLED_COMMAND_EXIT",result.returncode,flush=True)
 print("M04_OWNER_ARCHIVE_SHA256",manifest["jarvis-m04.pyz"],flush=True)
 print("M04_OWNER_MANIFEST_SHA256",sha256(dest/"SHA256.json"),flush=True)
 print("M04_OWNER_CAPTURE_COMMIT",report["commit"],flush=True)
 for item in report["sources"]:
  print("M04_OWNER_SOURCE",item["path"],item["blob"],item["sha256"],item["bytes"],item["segments"],item["coverage"],flush=True)
  for hit in item["search"]:
   print("M04_OWNER_SEARCH",item["path"],hit["query"],hit["matching_lines"],[x["line"] for x in hit["matches"]],flush=True)
 print("M04_OWNER_TOTAL_BYTES",report["total_bytes"],flush=True)
 print("M04_OWNER_DEST_MODE",oct(stat.S_IMODE(dest.stat().st_mode)),flush=True)
 print("PASS_SCOPE_M04_OWNER_MANUAL_PILOT_DELIVERED_AND_EXECUTED",flush=True)
except BaseException:
 shutil.rmtree(dest)
 raise

