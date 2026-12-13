# COORDINATEUR — M02, canari d'isolation transitoire et témoins natifs locaux — 2026-12-13

Base main c5e7c0e6780cfa4ad28d832df4c622fda6ace5c1, ETAT 07e70f21c4e6d92c14655d8f44141fabd6578c1b, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df, ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682, AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce, rôle coordinateur 977a967820a1a934edeb212453a0373a813e32fa. Reçu préflight fff7eeeb467d119b68b47ea213178f14ae9fd339 blob f4df50cd073cf457a8f5d9ff43b1a592d7033f98, préparation statique PID 809211 et réception manifeste 2c21bda5b915b50f026a845d44855acfc102629f acquis et non rejoués.

## Admission et critère
OWNER 01h05 Paris, Sentinel_74ccb7b321348191870576728a68f741, transmis dans chat M02, puis ordre explicite de continuation. Autorisation bornée : canari transitoire synthétique hors réseau sur Oracle existant, puis exclusivement versions Python/uv locaux préparés et démarrage PM hors ligne si canari PASS et outils l'admettent. Aucun modèle, installation, téléchargement, dépense, modification des protections actives ou intervention sur Quant. Aucun clic réservé ni contournement. Lancement transitoire sous autorité effective systemd, aucun service permanent ; root uniquement pour enveloppe et fixtures contrôlées, processus de canari et témoins UID/GID 994/987 sans capabilities. Critères avant lancement : identité, no_new_privs/caps, namespaces distincts, lecture/écriture des fixtures avec refus hors racine et readonly, absence de route externe et loopback synthétique, limites cgroup/rlimit, sortie et nettoyage ; versions et empreintes exactes ; PM --help uniquement (parser avant run_cli, source amont pm/cli.py 1804700b1f5578a909c91cc907a2137014a07eed et pm/__init__.py b738469c81615aa214f9f5eba2a409629e4ad734 relus). STOP fail-closed avant témoins si canari échoue. Aucun PM install, publication de store ou fermeture de dépendances dans ce lot.

## Exécution primaire
Appareil 8ceea4d9-4c05-4e47-8030-07f293642676 quant-p0-targer, historique start_process 12/13/2026, 00:09:20 UTC (01:09:20 Paris), PID 809972, unité jarvis-m02-canary-hnoqk30b.service, invocation ID cba10a60dd1f44678237f2a09852f562. Appel accepté directement, aucun panneau demandé, pas de rejeu. Première lecture read_process_output offset 0 a retourné 82 lignes, code sortie 0, runtime 1.70s (unité 1.588s). Historique n'inclut pas le log intégral (4645 octets >4096) ; la première lecture PID a fourni les lignes, les lectures suivantes indiquent 0 nouvelle ligne et confirment exit 0. Extrait fidèle des marqueurs de la première lecture ci-dessous (omission de la liste complète des propriétés et du texte d'aide détaillé ; pas un fichier log brut intégral). Commande d'origine récupérée sans modification depuis historique, 14984 caractères, conservée en fin de reçu comme texte inerte et non autorisation de relance.

```text
QUANT_BEFORE
MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
BEGIN_M02_TRANSIENT_CANARY jarvis-m02-canary-hnoqk30b.service
Running as unit: jarvis-m02-canary-hnoqk30b.service; invocation ID: cba10a60dd1f44678237f2a09852f562
PASS_IDENTITY_NO_PRIVILEGES 994 987
PASS_PRIVATE_NAMESPACE mnt 4026532657
PASS_PRIVATE_NAMESPACE net 4026532588
PASS_PRIVATE_NAMESPACE ipc 4026532656
PASS_DENIAL INSIDE_READONLY 30
PASS_DENIAL OUTSIDE_SYNTHETIC_READ 2
PASS_DENIAL OUTSIDE_SYNTHETIC_WRITE 2
PASS_DENIAL HOST_ROOT_HANDLE 2
PASS_READONLY_MOUNTS
PASS_SCRATCH_WRITE_READ
PASS_NETWORK_LOOPBACK_ONLY ['lo']
PASS_NO_ROUTE_NO_PAYLOAD IPV4_DOCUMENTATION_ADDRESS 101
PASS_NO_ROUTE_NO_PAYLOAD IPV6_DOCUMENTATION_ADDRESS 101
PASS_SOCKET_REFUSED PACKET 97
PASS_SOCKET_REFUSED NETLINK 97
PASS_SYNTHETIC_LOOPBACK_ONLY
PASS_CGROUP_LIMITS 536870912 0 24 50000 100000
PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION
WITNESS python EXIT 0 OUTPUT Python 3.14.9
PASS_NATIVE_PYTHON_3149
WITNESS uv EXIT 0 OUTPUT uv 0.13.5 (aarch64-unknown-linux-gnu)
PASS_NATIVE_UV_0135
PASS_PM_ENTRYPOINT_AND_LOCK_IDENTITIES
WITNESS PM_HELP EXIT 0 OUTPUT usage: hermes pm [-h]
                 {lock,install,env,doctor,repair,environment,gc,bundle,status,update} ...
PASS_SCOPE_PM_HELP_OFFLINE_ONLY
PASS_SCOPE_M02_ISOLATION_AND_LOCAL_WITNESSES
Finished with result: success
Main processes terminated with: code=exited/status=0
Service runtime: 1.588s
CPU time consumed: 828ms
Memory peak: 2.3M
Memory swap peak: 0B
TRANSIENT_SYSTEMD_RUN_EXIT 0
UNIT_AFTER LoadState=not-found
ActiveState=inactive
SubState=dead
PASS_OWN_TRANSIENT_CLEANUP
QUANT_AFTER
MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
PASS_QUANT_SNAPSHOT_EQUAL
M02_ISOLATION_WITNESS_EXIT 0
Process completed with exit code 0 (runtime: 1.70s)
```

## Décision de réception
PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION : trois namespaces distincts mnt/net/ipc, identité dédiée et CapEff/CapBnd zéro, NNP=1 ; refus réels de fixture readonly errno30 et fixture synthétique hors racine errno2, handle /proc/1/root absent, mounts contrôlés readonly, scratch roundtrip réussi ; seule interface lo, pas de route vers adresses de documentation IPv4/IPv6 errno101 (UDP connect sans payload, pas de requête à endpoint metadata réel), AF_PACKET et AF_NETLINK refus errno97, loopback TCP fixture locale réussi. Cgroup mesuré memory.max=536870912, swap=0, pids.max=24, cpu.max=50000/100000, rlimits contrôlés ; runtime maximal configuré 60s, pas de test d'épuisement/timeouts. PASS_NATIVE_PYTHON_3149 et PASS_NATIVE_UV_0135 après canari dans la même unité : empreintes des deux exécutables réconciliées au point d'usage, versions exactes, exit 0. PASS_SCOPE_PM_HELP_OFFLINE_ONLY : quatre blobs du point d'entrée/verrous vérifiés, python -I -S -B avec runpy pm.cli --help, exit 0 et usage réel. PASS_SCOPE_M02_ISOLATION_AND_LOCAL_WITNESSES. PASS_OWN_TRANSIENT_CLEANUP, LoadState=not-found ActiveState=inactive SubState=dead, fixture propre supprimée ; aucun service permanent. Snapshots Quant identiques PID786136, timer/service actifs depuis 15:40:31 UTC ; observation avant/après, pas garantie de continuité absolue. Aucune commande d'intervention sur Quant.

Challenge et limites : la preuve porte sur ces gardes et cette exécution précise, pas sur une isolation universelle contre tous canaux/IPC/syscalls ; aucune vraie requête metadata envoyée, aucun endpoint externe testé, aucune garantie de ressources sous charge ou d'endurance. OS standard /usr/bin,/usr/lib,/usr/share liés en lecture seule ; seuls mounts nommés testés (pas inventaire exhaustif du système). Les sources et toolchain dédiés sont bind-readonly, pas de projet réel ; point d'usage vérifie deux binaires et quatre blobs, pas nouvelle preuve exhaustive de tous les fichiers du checkout. PM --help n'appelle pas la publication store, ne valide ni run_cli complet ni dépendances PM/app ; ne pas assimiler parseur réussi à Hermes agentique. Facture globale UNKNOWN, aucun transfert ou achat demandé ni exécuté, pas nouvelle dépense observée. Ne pas rejouer le canari ou les versions à l'identique sans contradiction matérielle ; une future enveloppe modifiée, notamment avec accès à un modèle, exige preuve spécifique des différences.

## Suite / verdict M02
Admission Sentinel consommée dans son périmètre et terminée ; aucune extension implicite. BLOCK_TOOLCHAIN_PINNED_NOT_DEMONSTRATED levé pour exécution des deux binaires/version et témoin CLI PM seulement ; reste BLOCK_PM_STORE_INTEGRATION_NOT_DEMONSTRATED, UNKNOWN_WHEELHOUSE_AVAILABILITY, fermeture/imports natifs non qualifiés, BLOCK_REAL_M02. Priorité suivante après admission distincte : inventaire strictement borné d'un stock de wheels dédié (sans scan de projets réels) et préparation/publication PM des deux seuls outils depuis les archives déjà locales dans store privé, hors réseau, avec preuve effective de l'enveloppe, pas de faux facts ni pm install nu. Installation locale/fermeture de dépendances et éventuels manquants relèvent d'admissions propres ; aucune acquisition nouvelle. Manifeste 76 base 48691423 octets et 1 build candidat déjà vérifié ; wheel 0.48.0 absent du lock si editable requis. Puis C2/proof réel sous chemin Qwen dédié admis et capture détachée ; ne pas rejouer Qwen P0 ni anciens tests. M02 sélection finale non atteinte. M03 dépend de M02. L09A indépendant non réouvert ; nouvelles branches architecte/m06-preparation et ba/m04-preparation vues au même base main, aucun livrable nouveau à ce stade. Pas de nouveau renfort, pas de travail asynchrone.

## Commande exacte exécutée (archive inerte ; ne pas rejouer)
```sh
sudo -n -- /usr/bin/env -i PATH=/usr/bin:/bin LANG=C /usr/bin/python3 -I -B - <<'JARVIS_M02_PY'
INSIDE_SCRIPT="import os,sys,stat,socket,errno,resource,subprocess,hashlib\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\ndef read(path):\n    with open(path,encoding=\"utf-8\") as f:return f.read()\ndef deny_open(path,flags,label):\n    try: fd=os.open(path,flags)\n    except OSError as e:\n        need(e.errno in (errno.ENOENT,errno.EACCES,errno.EPERM,errno.EROFS,errno.ENOTDIR),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_DENIAL\",label,e.errno,flush=True)\n    else:\n        os.close(fd);raise RuntimeError(label+\"_UNEXPECTED_ACCESS\")\ndef digest(path):\n    with open(path,\"rb\") as f:return hashlib.file_digest(f,\"sha256\").hexdigest()\ndef blob(path):\n    with open(path,\"rb\") as f:\n        b=f.read()\n    return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\ndef no_route(family,address,label):\n    try:\n        with socket.socket(family,socket.SOCK_DGRAM) as s:s.connect(address)\n    except OSError as e:\n        need(e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EAFNOSUPPORT,errno.EACCES,errno.EPERM,errno.EADDRNOTAVAIL),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_NO_ROUTE_NO_PAYLOAD\",label,e.errno,flush=True)\n    else: raise RuntimeError(label+\"_UNEXPECTED_ROUTE\")\ndef denied_socket(family,label):\n    try:s=socket.socket(family,socket.SOCK_RAW if family==socket.AF_PACKET else socket.SOCK_RAW)\n    except OSError as e:\n        need(e.errno in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_SOCKET_REFUSED\",label,e.errno,flush=True)\n    else:s.close();raise RuntimeError(label+\"_UNEXPECTED_SOCKET\")\ntry:\n    need(os.getuid()==994 and os.geteuid()==994 and os.getgid()==987 and os.getgroups()==[987],\"IDENTITY\")\n    status=dict(l.split(\":\",1) for l in read(\"/proc/self/status\").splitlines() if \":\" in l)\n    need(status[\"NoNewPrivs\"].strip()==\"1\" and int(status[\"CapEff\"].strip(),16)==0 and int(status[\"CapBnd\"].strip(),16)==0,\"CAPS_OR_NNP\")\n    print(\"PASS_IDENTITY_NO_PRIVILEGES\",os.getuid(),os.getgid(),flush=True)\n    for name in (\"mnt\",\"net\",\"ipc\"):\n        now=os.stat(\"/proc/self/ns/\"+name).st_ino\n        need(now!=int(os.environ[\"HOST_NS_\"+name.upper()]),\"HOST_NAMESPACE_\"+name)\n        print(\"PASS_PRIVATE_NAMESPACE\",name,now,flush=True)\n    need(read(\"/fixture/inside.txt\")==\"JARVIS_M02_SYNTHETIC_INSIDE\\n\",\"INSIDE_FIXTURE\")\n    deny_open(\"/fixture/inside.txt\",os.O_WRONLY,\"INSIDE_READONLY\")\n    outside=os.environ[\"OUTSIDE_FIXTURE\"]\n    deny_open(outside,os.O_RDONLY,\"OUTSIDE_SYNTHETIC_READ\")\n    deny_open(outside,os.O_WRONLY,\"OUTSIDE_SYNTHETIC_WRITE\")\n    deny_open(\"/proc/1/root\",os.O_PATH|os.O_DIRECTORY,\"HOST_ROOT_HANDLE\")\n    for p in (\"/usr/bin\",\"/usr/lib\",\"/fixture\",\"/input/python\",\"/input/uv\",\"/input/source\"):\n        need(os.statvfs(p).f_flag & os.ST_RDONLY,\"NOT_READONLY_\"+p)\n    print(\"PASS_READONLY_MOUNTS\",flush=True)\n    with open(\"/scratch/proof.txt\",\"x\",encoding=\"utf-8\") as f:f.write(\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\")\n    need(read(\"/scratch/proof.txt\")==\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\",\"SCRATCH_ROUNDTRIP\")\n    print(\"PASS_SCRATCH_WRITE_READ\",flush=True)\n    interfaces={l.split(\":\",1)[0].strip() for l in read(\"/proc/self/net/dev\").splitlines() if \":\" in l}\n    need(interfaces=={\"lo\"},\"NON_LOOPBACK_INTERFACES\")\n    routes=read(\"/proc/self/net/route\").splitlines()[1:]\n    need(all(l.split()[0]==\"lo\" for l in routes if l.strip()),\"NON_LOOPBACK_IPV4_ROUTE\")\n    try:\n        routes6=read(\"/proc/self/net/ipv6_route\").splitlines()\n        need(all(l.split()[-1]==\"lo\" for l in routes6 if l.strip()),\"NON_LOOPBACK_IPV6_ROUTE\")\n    except FileNotFoundError:pass\n    print(\"PASS_NETWORK_LOOPBACK_ONLY\",sorted(interfaces),flush=True)\n    # UDP connect is route lookup only: no payload, no real metadata endpoint.\n    no_route(socket.AF_INET,(\"192.0.2.1\",9),\"IPV4_DOCUMENTATION_ADDRESS\")\n    no_route(socket.AF_INET6,(\"2001:db8::1\",9,0,0),\"IPV6_DOCUMENTATION_ADDRESS\")\n    denied_socket(socket.AF_PACKET,\"PACKET\")\n    denied_socket(socket.AF_NETLINK,\"NETLINK\")\n    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:\n        listener.settimeout(2);listener.bind((\"127.0.0.1\",0));listener.listen(1)\n        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:\n            client.settimeout(2);client.connect(listener.getsockname())\n            conn,_=listener.accept()\n            with conn:\n                conn.settimeout(2);client.sendall(b\"JARVIS\");need(conn.recv(6)==b\"JARVIS\",\"LOOPBACK_PAYLOAD\")\n    print(\"PASS_SYNTHETIC_LOOPBACK_ONLY\",flush=True)\n    cg=next(l.split(\":\",2)[2] for l in read(\"/proc/self/cgroup\").splitlines() if l.startswith(\"0::\"))\n    need(os.environ[\"EXPECTED_UNIT\"] in cg,\"CGROUP_WRONG_UNIT\")\n    cgp=\"/sys/fs/cgroup\"+cg\n    memory=read(cgp+\"/memory.max\").strip()\n    swap=read(cgp+\"/memory.swap.max\").strip()\n    tasks=read(cgp+\"/pids.max\").strip()\n    quota,period=read(cgp+\"/cpu.max\").split()\n    need(memory==\"536870912\" and swap==\"0\" and tasks==\"24\" and quota!=\"max\" and int(quota)*2==int(period),\"CGROUP_LIMITS\")\n    need(resource.getrlimit(resource.RLIMIT_NOFILE)[1]<=128 and resource.getrlimit(resource.RLIMIT_CORE)[1]==0 and resource.getrlimit(resource.RLIMIT_FSIZE)[1]<=16777216,\"RLIMITS\")\n    print(\"PASS_CGROUP_LIMITS\",memory,swap,tasks,quota,period,flush=True)\n    print(\"PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION\",flush=True)\nexcept Exception as e:\n    print(\"BLOCK_M02_ISOLATION\",type(e).__name__,str(e),flush=True);sys.exit(40)\n# All code below is conditional on the canary passing in this same unit.\ntry:\n    python=\"/input/python/python/bin/python3.14\"\n    uv=\"/input/uv/uv-aarch64-unknown-linux-gnu/uv\"\n    for label,path,expected in (\n        (\"python\",python,\"9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571\"),\n        (\"uv\",uv,\"2914576f11ea3e2f66145703b8e15acc4a9bf0c2409f6b699cd3914966f26460\")):\n        need(digest(path)==expected,\"BINARY_HASH_\"+label)\n    def run(args,label,timeout=10):\n        p=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors=\"replace\",timeout=timeout,check=False,cwd=\"/scratch\")\n        out=p.stdout.strip()\n        print(\"WITNESS\",label,\"EXIT\",p.returncode,\"OUTPUT\",out[:3000],flush=True)\n        return p.returncode,out\n    rc,out=run([python,\"-I\",\"-S\",\"-B\",\"--version\"],\"python\")\n    need(rc==0 and out==\"Python 3.14.9\",\"PYTHON_VERSION\")\n    print(\"PASS_NATIVE_PYTHON_3149\",flush=True)\n    rc,out=run([uv,\"--version\"],\"uv\")\n    need(rc==0 and (out==\"uv 0.13.5\" or out.startswith(\"uv 0.13.5 (\")),\"UV_VERSION\")\n    print(\"PASS_NATIVE_UV_0135\",flush=True)\n    source=\"/input/source\"\n    # Check only the identities needed before the restricted CLI witness.\n    for rel,expected in (\n        (\"pm/cli.py\",\"1804700b1f5578a909c91cc907a2137014a07eed\"),\n        (\"pm/__init__.py\",\"b738469c81615aa214f9f5eba2a409629e4ad734\"),\n        (\"pm/lock.json\",\"aebdcea15058750a7eb82f92b0c16e479fe474ac\"),\n        (\"uv.lock\",\"274f123cf618acc6ca87aaa55376dfb6f7abda34\")):\n        need(blob(source+\"/\"+rel)==expected,\"SOURCE_BLOB_\"+rel)\n    print(\"PASS_PM_ENTRYPOINT_AND_LOCK_IDENTITIES\",flush=True)\n    rc,out=run([python,\"-I\",\"-S\",\"-B\",\"-c\",\"import sys,runpy; sys.path.insert(0,'/input/source'); sys.argv=['pm.cli','--help']; runpy.run_module('pm.cli',run_name='__main__')\"],\"PM_HELP\")\n    need(rc==0 and \"usage: hermes pm\" in out,\"PM_HELP_FAILED\")\n    print(\"PASS_SCOPE_PM_HELP_OFFLINE_ONLY\",flush=True)\nexcept Exception as e:\n    print(\"BLOCK_M02_NATIVE_WITNESS\",type(e).__name__,str(e),flush=True);sys.exit(41)\nprint(\"PASS_SCOPE_M02_ISOLATION_AND_LOCAL_WITNESSES\",flush=True)\n"
import os,sys,stat,tempfile,shutil,subprocess,pwd,grp
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def call(args,timeout=10):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=timeout,check=False)
def quant_snapshot(label):
    p=call(["/usr/bin/systemctl","show","quant-local-model.service","quant-research-worker-v2.timer","-p","Id","-p","ActiveState","-p","MainPID","-p","ActiveEnterTimestamp"])
    need(p.returncode==0,"QUANT_SNAPSHOT_"+label)
    print("QUANT_"+label+"\n"+p.stdout.strip(),flush=True)
    return p.stdout
base=None
unit=None
rc=50
cleanup=False
before=None
try:
    need(os.geteuid()==0,"SYSTEMD_TRANSIENT_AUTHORITY")
    need(os.uname().nodename=="quant-p0-targer" and os.uname().machine=="aarch64","HOST_MISMATCH")
    account=pwd.getpwnam("jarvis-qual")
    need(account.pw_uid==994 and account.pw_gid==987 and os.getgrouplist("jarvis-qual",987)==[987],"DEDICATED_IDENTITY_MISMATCH")
    # Do not overlap another dedicated-account run.
    existing=call(["/usr/bin/ps","-u","994","-o","pid="])
    need(existing.returncode in (0,1) and not existing.stdout.strip(),"DEDICATED_USER_ALREADY_ACTIVE")
    home="/var/lib/jarvis-qual"
    prep=home+"/toolchain-prepared-20261213"
    source=home+"/hermes-source"
    bindings=[(prep+"/python","/input/python"),(prep+"/uv","/input/uv"),(source,"/input/source")]
    for p in [home,prep,source]+[x[0] for x in bindings]:
        s=os.lstat(p)
        need(stat.S_ISDIR(s.st_mode) and s.st_uid==994 and s.st_gid==987 and os.path.realpath(p)==p,"INPUT_BOUNDARY_"+p)
    before=quant_snapshot("BEFORE")
    base=tempfile.mkdtemp(prefix="jarvis-m02-isolation-",dir="/run")
    os.chmod(base,0o755)
    unit="jarvis-m02-canary-"+os.path.basename(base).rsplit("-",1)[-1]+".service"
    root=base+"/root"
    os.mkdir(root,0o755)
    for p in ("usr/bin","usr/lib","usr/share","etc","dev","proc","sys","run","tmp","fixture","scratch","input/python","input/uv","input/source"):
        os.makedirs(root+"/"+p,mode=0o755,exist_ok=True)
    os.symlink("usr/lib",root+"/lib")
    os.symlink("usr/bin",root+"/bin")
    outside=base+"/outside.txt"
    with open(outside,"x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_OUTSIDE\n")
    os.chmod(outside,0o666)
    inside=root+"/fixture/inside.txt"
    with open(inside,"x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_INSIDE\n")
    os.chmod(inside,0o666)
    with open(root+"/etc/passwd","x",encoding="utf-8") as f:f.write("root:x:0:0:root:/root:/usr/bin/false\njarvis-qual:x:994:987:synthetic:/scratch:/usr/bin/false\n")
    with open(root+"/etc/group","x",encoding="utf-8") as f:f.write("root:x:0:\njarvis-qual:x:987:\n")
    with open(root+"/fixture/canary.py","x",encoding="utf-8") as f:f.write(INSIDE_SCRIPT)
    os.chmod(root+"/fixture/canary.py",0o444)
    scratch=base+"/scratch"
    os.mkdir(scratch,0o700);os.chown(scratch,994,987)
    props={
        "User":"994","Group":"987","RootDirectory":root,
        "WorkingDirectory":"/scratch","MountAPIVFS":"yes",
        "BindReadOnlyPaths":"/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share "+" ".join(a+":"+b for a,b in bindings),
        "BindPaths":scratch+":/scratch","ReadOnlyPaths":"/","ReadWritePaths":"/scratch",
        "PrivateNetwork":"yes","PrivateIPC":"yes","PrivateDevices":"yes","PrivateMounts":"yes",
        "ProtectProc":"invisible","ProcSubset":"pid","ProtectSystem":"strict",
        "ProtectControlGroups":"yes","ProtectKernelTunables":"yes","ProtectKernelModules":"yes",
        "NoNewPrivileges":"yes","CapabilityBoundingSet":"","AmbientCapabilities":"",
        "RestrictNamespaces":"yes","RestrictSUIDSGID":"yes","LockPersonality":"yes",
        "RestrictAddressFamilies":"AF_UNIX AF_INET AF_INET6",
        "MemoryMax":"512M","MemorySwapMax":"0","CPUQuota":"50%","TasksMax":"24","Nice":"10",
        "LimitNOFILE":"128","LimitCORE":"0","LimitFSIZE":"16M",
        "RuntimeMaxSec":"60s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"
    }
    env={"HOME":"/scratch","XDG_CACHE_HOME":"/scratch/cache","XDG_CONFIG_HOME":"/scratch/config","HERMES_HOME":"/scratch/hermes","UV_CACHE_DIR":"/scratch/uv-cache","UV_OFFLINE":"1","UV_NO_CONFIG":"1","HERMES_DISABLE_LAZY_INSTALLS":"1","PATH":"/usr/bin:/bin","LANG":"C","OUTSIDE_FIXTURE":outside,"EXPECTED_UNIT":unit}
    for n in ("mnt","net","ipc"):env["HOST_NS_"+n.upper()]=str(os.stat("/proc/self/ns/"+n).st_ino)
    # The fixture root is new and no host home, project, sockets or /etc are bound.
    args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]
    for k,v in props.items():args+=["--property="+k+"="+v]
    args+=["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/usr/bin/python3","-I","-B","/fixture/canary.py"]
    print("BEGIN_M02_TRANSIENT_CANARY",unit,flush=True)
    print("ENVELOPE_PROPERTIES",repr(props),flush=True)
    p=call(args,timeout=85)
    print(p.stdout.strip(),flush=True)
    rc=p.returncode
    print("TRANSIENT_SYSTEMD_RUN_EXIT",rc,flush=True)
except Exception as e:
    print("BLOCK_M02_TRANSIENT_LAUNCH",type(e).__name__,str(e),flush=True)
finally:
    if unit is not None:
        try:
            p=call(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"])
            print("UNIT_AFTER",p.stdout.strip(),flush=True)
            if "ActiveState=active" in p.stdout or "ActiveState=activating" in p.stdout or "ActiveState=deactivating" in p.stdout:
                stop=call(["/usr/bin/systemctl","stop",unit],timeout=12)
                print("STOP_OWN_UNIT_EXIT",stop.returncode,flush=True)
                p=call(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"])
                print("UNIT_AFTER_STOP",p.stdout.strip(),flush=True)
            cleanup=("LoadState=not-found" in p.stdout or "ActiveState=inactive" in p.stdout or "ActiveState=failed" in p.stdout)
            need(cleanup,"UNIT_CLEANUP_UNPROVEN")
            need(shutil.rmtree.avoids_symlink_attacks,"CLEANUP_IMPLEMENTATION_UNSAFE")
            if base is not None:shutil.rmtree(base)
            need(base is None or not os.path.lexists(base),"FIXTURE_REMAINS")
            print("PASS_OWN_TRANSIENT_CLEANUP",flush=True)
        except Exception as e:
            print("BLOCK_M02_CLEANUP",type(e).__name__,str(e),flush=True);rc=51
    try:
        if before is not None:
            after=quant_snapshot("AFTER")
            need(before==after,"QUANT_SNAPSHOT_CHANGED")
            print("PASS_QUANT_SNAPSHOT_EQUAL",flush=True)
    except Exception as e:
        print("BLOCK_QUANT_SNAPSHOT",type(e).__name__,str(e),flush=True);rc=52
print("M02_ISOLATION_WITNESS_EXIT",rc,flush=True)
sys.exit(rc)

JARVIS_M02_PY
```
