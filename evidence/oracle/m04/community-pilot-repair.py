import os,sys,json,hashlib,stat,subprocess
from pathlib import Path
root=Path(__file__).resolve().parent
assert "M04_PACKAGE_TARGET_EXIT 0" in (root/"package-target-green.log").read_text()
os.umask(0o077)
dest=Path.home()/"Downloads"/"JARVIS-M04-pilote-1f2c3e18"
s=dest.lstat()
assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid()==501 and stat.S_IMODE(s.st_mode)==0o700
def sha(data):return hashlib.sha256(data).hexdigest()
original={}
for name,expected in [("SHA256.json","a319ff61d8cc7a4b6bed078fd727fc046fc9c81ed29c31779a47a9a12f6f13da"),("SHA256-CIBLE.json","e237450ed6d2f55b6cdc64d1a294b52fd91ecefa76409bcddb3155dcb8dd1243")]:
 p=dest/name
 assert not p.is_symlink() and p.is_file()
 original[name]=(p.read_bytes(),stat.S_IMODE(p.stat().st_mode))
 assert sha(original[name][0])==expected
 manifest=json.loads(original[name][0])
 for rel,h in manifest.items():
  f=dest/rel
  assert not f.is_symlink() and f.is_file() and sha(f.read_bytes())==h
 print("PRIOR_MANIFEST_VERIFIED",name,len(manifest),flush=True)
for name in ("lire","LISEZ-MOI.txt","LISEZ-MOI-CIBLE.txt"):
 p=dest/name
 assert not p.is_symlink() and p.is_file()
 original[name]=(p.read_bytes(),stat.S_IMODE(p.stat().st_mode))
old=original["lire"][0].decode()
anchor='exec /usr/local/bin/python3 -I -B "$d/jarvis-m04.pyz"'
assert old.count(anchor)==1
fixed=old.replace(anchor,'''exec /usr/local/bin/python3 -I -B -c 'import sys; sys.path.insert(0,sys.argv.pop(1)); from jarvis.owner_document import main; sys.exit(main())' "$d/jarvis-m04.pyz"''')
readme=original["LISEZ-MOI.txt"][0].decode()+"\nCorrectif : le lanceur lire propage maintenant le code de refus 2 ; ne pas invoquer directement l'ancienne archive .pyz, dont le point d'entrée historique ne propage pas ce code. La version améliorée lire-cible permet aussi --page et renvoie les indices de pages.\n"
readme2=original["LISEZ-MOI-CIBLE.txt"][0].decode().replace("L'ancien lire est conservé mais son code de sortie peut être 0 en cas de refus. Utiliser lire-cible, dont le code 2 est vérifié.","Le lanceur historique lire a également été réparé et testé. Préférer lire-cible pour les indices de pages ; ne pas invoquer directement l'ancienne archive .pyz.")
assert readme2!=original["LISEZ-MOI-CIBLE.txt"][0].decode()
new={"lire":fixed.encode(),"LISEZ-MOI.txt":readme.encode(),"LISEZ-MOI-CIBLE.txt":readme2.encode()}
for name in ("SHA256.json","SHA256-CIBLE.json"):
 manifest=json.loads(original[name][0])
 for rel in manifest:
  if rel in new:manifest[rel]=sha(new[rel])
 new[name]=(json.dumps(manifest,indent=2)+"\n").encode()
def replace(name,data):
 tmp=dest/(".m04-repair-"+name)
 with tmp.open("xb") as f:f.write(data)
 try:
  tmp.chmod(original[name][1])
  os.replace(tmp,dest/name)
 finally:
  if tmp.exists():tmp.unlink()
changed=[]
try:
 for name,data in new.items():
  assert (dest/name).read_bytes()==original[name][0]
  replace(name,data);changed.append(name)
 env={"PATH":os.defpath,"HOME":str(root/"home"),"TMPDIR":str(root/"scratch"),"LANG":"C.UTF-8"}
 for launcher in ("lire","lire-cible"):
  valid=subprocess.run([str(dest/launcher),"--find","M04 — DEV lecteur","--limit","1"],env=env,capture_output=True,timeout=20)
  invalid=subprocess.run([str(dest/launcher),"--find",""],env=env,capture_output=True,timeout=20)
  assert valid.returncode==0 and json.loads(valid.stdout)["total_bytes"]==92037
  assert invalid.returncode==2 and not invalid.stdout and b'"status":"BLOCK"' in invalid.stderr
  print("OWNER_LAUNCHER_EXIT",launcher,valid.returncode,invalid.returncode,flush=True)
 for name in ("SHA256.json","SHA256-CIBLE.json"):
  manifest=json.loads((dest/name).read_bytes())
  assert all(sha((dest/rel).read_bytes())==h for rel,h in manifest.items())
  print("OWNER_UPDATED_MANIFEST",name,sha((dest/name).read_bytes()),len(manifest),flush=True)
 assert sha((dest/"jarvis-m04.pyz").read_bytes())=="5e805fa0632d36b140984075fee1e1c1654232d07aa42c358315cdea78d9fdde"
 assert sha((dest/"jarvis-m04-cible.pyz").read_bytes())=="53c2071ffb9a407d277ab820ede27c6ab452a96ef193bcafe75edf3c2dca0da9"
 print("OWNER_BOTH_ARCHIVES_UNCHANGED",flush=True)
 print("PASS_SCOPE_M04_OWNER_EXIT_PROPAGATION_REPAIR",flush=True)
except BaseException:
 for name in reversed(changed):replace(name,original[name][0])
 raise

