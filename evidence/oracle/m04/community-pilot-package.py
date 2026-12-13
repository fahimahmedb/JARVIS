import os,sys,json,hashlib,zipapp,shutil,subprocess,stat
from pathlib import Path
root=Path(__file__).resolve().parent
assert "M04_TARGET_EXIT 0" in (root/"target.log").read_text()
os.umask(0o077)
dest=Path.home()/"Downloads"/"JARVIS-M04-pilote-1f2c3e18"
s=dest.lstat()
assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid()==501 and stat.S_IMODE(s.st_mode)==0o700
assert hashlib.sha256((dest/"SHA256.json").read_bytes()).hexdigest()=="a319ff61d8cc7a4b6bed078fd727fc046fc9c81ed29c31779a47a9a12f6f13da"
manifest=json.loads((dest/"SHA256.json").read_text())
assert len(manifest)==7
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert all(sha(dest/p)==v for p,v in manifest.items())
print("OLD_OWNER_MANIFEST_OK",len(manifest),flush=True)
build=root/"app-source-fixed";build.mkdir()
# No upstream package in the OWNER archive; same JARVIS modules only.
shutil.copytree(root/"jarvis",build/"jarvis")
stage=root/"bundle-fixed";stage.mkdir()
(build/"__main__.py").write_text("import sys\nfrom jarvis.owner_document import main\nsys.exit(main())\n")
zipapp.create_archive(build,stage/"jarvis-m04-cible.pyz",compressed=True)
launcher='''#!/bin/sh
set -eu
d=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
exec /usr/local/bin/python3 -I -B "$d/jarvis-m04-cible.pyz" --capture "$d/capture" --commit 1f2c3e1842a3dd9adfffc95ce0e82381d212f99f --source ETAT.md=7f9b7dfedfe39479622143efe87927f5a446bb4d --source ROADMAP.md=5da501120238efb57ae48c649acac61bd8f2250c "$@"
'''
(stage/"lire-cible").write_text(launcher)
(stage/"lire-cible").chmod(0o700)
readme="""JARVIS M04 — navigation documentaire ciblée, version additionnelle
Code 1a786048dbb41e619f91de05dd3e03245af4c11a ; capture historique inchangée 1f2c3e1842a3dd9adfffc95ce0e82381d212f99f.
Dans Terminal :
  "$HOME/Downloads/JARVIS-M04-pilote-1f2c3e18/lire-cible" --find "M04 — DEV lecteur" --limit 2
Chaque extrait donne pages (indices à partir de 0), start_byte, end_byte.
Pour afficher une page exacte :
  "$HOME/Downloads/JARVIS-M04-pilote-1f2c3e18/lire-cible" --page ETAT.md=0
Adapter l'indice à celui indiqué par la recherche ; deux pages maximum par invocation.
Recherche littérale sensible à la casse, première occurrence par ligne, dernières lignes correspondantes. Aucun jugement sémantique ni preuve de compréhension du modèle.
Aucun réseau, modèle ni mise à jour automatique. L'ancien lire est conservé mais son code de sortie peut être 0 en cas de refus. Utiliser lire-cible, dont le code 2 est vérifié.
"""
(stage/"LISEZ-MOI-CIBLE.txt").write_text(readme)
new_files=["jarvis-m04-cible.pyz","lire-cible","LISEZ-MOI-CIBLE.txt","SHA256-CIBLE.json"]
assert all(not (dest/n).exists() and not (dest/n).is_symlink() for n in new_files)
installed=[]
try:
 for n in new_files[:3]:
  data=(stage/n).read_bytes()
  # Exclusive creation; no replacement of the prior pilot.
  with (dest/n).open("xb") as f:f.write(data)
  installed.append(n)
  (dest/n).chmod(stat.S_IMODE((stage/n).stat().st_mode))
  assert sha(dest/n)==sha(stage/n)
 env={"PATH":os.defpath,"HOME":str(root/"home"),"TMPDIR":str(root/"scratch"),"LANG":"C.UTF-8"}
 def run(args):
  p=subprocess.run([str(dest/"lire-cible"),*args],env=env,capture_output=True,timeout=20)
  if p.returncode:raise RuntimeError("PILOT_EXIT_"+str(p.returncode))
  return json.loads(p.stdout),len(p.stdout)
 report,searchbytes=run(["--find","M04 — DEV lecteur","--limit","2"])
 assert report["mode"]=="HISTORICAL_CAPTURE_ONLY" and report["total_bytes"]==92037
 hit=report["sources"][0]["search"][0]["matches"][-1]
 assert hit["line"]==14 and hit["pages"]
 assert all(x["coverage"]=="COMPLETE_VERIFIED" for x in report["sources"])
 args=[]
 for index in hit["pages"]:
  args.extend(["--page","ETAT.md="+str(index)])
 pages,pagebytes=run(args)
 requested=pages["sources"][0]["requested_pages"]
 assert [p["index"] for p in requested]==hit["pages"]
 # Verify the exact excerpt's bytes against the independently returned pages.
 raw=b"".join(p["text"].encode() for p in requested)
 start=hit["start_byte"]-requested[0]["start"]
 end=hit["end_byte"]-requested[0]["start"]
 assert raw[start:end].decode()==hit["excerpt"]
 print("OWNER_SEARCH_AND_PAGE_MATCH",hit["line"],hit["pages"],hit["start_byte"],hit["end_byte"],flush=True)
 print("OWNER_SEARCH_JSON_BYTES",searchbytes,"PAGE_JSON_BYTES",pagebytes,flush=True)
 bad=subprocess.run([str(dest/"lire-cible"),"--page","ETAT.md=99"],env=env,capture_output=True,timeout=20)
 assert bad.returncode==2 and not bad.stdout and b'"status":"BLOCK"' in bad.stderr
 print("OWNER_BAD_PAGE_EXIT",bad.returncode,flush=True)
 assert all(sha(dest/p)==v for p,v in manifest.items())
 additions={n:sha(dest/n) for n in new_files[:3]}
 with (dest/new_files[3]).open("x") as f:f.write(json.dumps(additions,indent=2)+"\n")
 installed.append(new_files[3])
 print("OWNER_CIBLE_ARCHIVE_SHA256",additions["jarvis-m04-cible.pyz"],flush=True)
 print("OWNER_CIBLE_MANIFEST_SHA256",sha(dest/new_files[3]),flush=True)
 print("OWNER_DELIVERED_PATH",dest/"lire-cible",flush=True)
 print("OLD_PILOT_PRESERVED",len(manifest),flush=True)
 print("PASS_SCOPE_M04_OWNER_TARGETED_PAGE_PILOT",flush=True)
except BaseException:
 for n in reversed(installed):(dest/n).unlink()
 raise

