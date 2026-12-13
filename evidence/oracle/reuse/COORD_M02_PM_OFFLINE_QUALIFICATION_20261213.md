# COORDINATEUR — M02 qualification native isolée du store et du gestionnaire PM — 2026-12-13

Reprise exclusive M02 au main 13b6095db5f380ebf88c27a0fffe114df660052d, ETAT blob 6a556a26c858b91a1c2dc7d8d8faa8111367cff6, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df, AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce, rôle 977a967820a1a934edeb212453a0373a813e32fa. Skills project-recovery b5b5f4f59aa571f608dcbfe17463d9213db35b93 et autonomous-execution 107a4cb2452be10c87c46d949c09867f3d6c379c. Admission OWNER relayée explicitement dans chat 01h37:50 Paris, Sentinel_2a9892cfbd8081919902ee137bd2edcd, puis ordre de poursuivre : publication native des deux seuls outils locaux et installation/qualification du seul gestionnaire PM avec quatre roues locales, identité dédiée, confinement hors réseau prouvé, aucun téléchargement/dépendance supplémentaire, accès projet réel, modification protection, lancement Hermes+Qwen ou dépense. Identité Sentinel rapportée par OWNER et non interrogée directement. Reçus c6669172c0238a241e7605c203cd8413ffc31378 (blob 52c4ecfb82bdce5042ba22921f931a115d0fd169), cb107e5501d557063326dbe90c638cfefe4e9ba8 (blob e6c14d14a59f6f14be0560dfe9f6aaea4eb996b1), da1ae831ceb111654f58dd58ea906f6852042b32 (blob b2d958afee9b2cea404a92ca3541f49d61c48510) relus. Historique Oracle 00:28Z et suivants : acquisition PID 810246 terminée, dernier contrôle 00:42:59Z PID 810327, pas de lancement PM antérieur observé. Aucun rejeu des acquisitions/arbitrages ni canari historique autonome.

## Exécution et critères
Appareil Oracle 8ceea4d9-4c05-4e47-8030-07f293642676, quant-p0-targer, historique start_process 12/13/2026, 00:46:15 UTC, PID 810366, unité jarvis-m02-pm-bzxsm4u7.service, invocation 9ec03faa78a144668433473ba1142319. Appel accepté directement, aucun clic réservé. Adaptation minimale du profil historique à cette seule instance : lecture seule des archives/wheels/source/Python bootstrap, scratch privé neuf persistant /var/lib/jarvis-qual/pm-qual-20261213-sentinel-2a9892cf monté /scratch dans la racine isolée, pas de montage du HOME hôte. Garde réserve disque 18 000 000 Kio + 2 Gio, compte 994/987 sans groupe additionnel et aucune activité dédiée préexistante. Limite fichier portée à 128 Mio pour les binaires épinglés, runtime unité 180s ; cgroup 512 Mio/0 swap/24 tâches/50% CPU, aucun changement de protection globale. Limite fichier n'est pas quota disque total ; réserve vérifiée à l'entrée, taille globale après non mesurée. Root seulement pour enveloppe/fixtures nouvelles ; code amont sous identité dédiée sans capabilities. Réutilisation du canari de sécurité dans la nouvelle instance avant import/exécution tiers, échec = arrêt. Choix de dossier neuf dédié et chemin interne /scratch ; ne pas lancer les exécutables sur l'hôte hors enveloppe ni présumer leur portabilité ailleurs.

Contrôles préalables réels : identité/caps/NNP, namespaces mnt/net/ipc distincts, lecture/écriture de fixture négative et refus host root, entrées readonly, lo seule, route IPv4/IPv6 de documentation refusée sans payload, AF_PACKET/AF_NETLINK refusées, TCP local synthétique, cgroup/rlimits. Source HEAD 750c82d8c6ea29fe0d431cd71d4baef86692eb64, git status vide, sept blobs PM/verrous exacts, rehash des deux archives et quatre wheels avant et après. Résolution effective des racines store/writable/partials/facts/cache/home sous /scratch ; chaîne walk uv exactement python puis uv, target linux-arm64, store et destination absents. Deux copies privées hashées dans cache natif fetch-<sha256>, jamais déplacement des originaux. Appel direct pm.install.ensure("uv", explicit=True, verify=True), puis _toolchain(realize=False), exactement deux facts natifs, version/target/artifact/digest des arbres vérifiés, empreintes des binaires et versions exactes. Appel stage_manager_runtime offline=True, wheelhouse de quatre fichiers readonly, cache indépendant. Exécutable de stage, marqueur natif, is_runtime, sys.prefix et origines des imports vérifiés, métadonnées exactement quatre versions et aucune autre distribution ; aucun selected.json. Aucun stamp ou fact fabriqué, aucun projet applicatif installé, aucune sélection persistante standard ni worker/modèle lancé. Test réussi, pas une revue indépendante.

## Résultat primaire
PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION ; PASS_SCOPE_M02_NATIVE_TOOL_STORE ; PASS_SCOPE_M02_PM_MANAGER_OFFLINE_EXACT_FOUR ; PASS_OWN_TRANSIENT_CLEANUP ; PASS_QUANT_SNAPSHOT_EQUAL ; M02_PM_QUAL_EXIT 0. Unité not-found/inactive/dead, fixture transitoire supprimée, stockage PM dédié conservé. Service runtime 21.169s, processus 21.29s, exit 0. Quant modèle PID786136 et timer actifs depuis 15:40:31 UTC, snapshots identiques avant/après ; observation bornée, pas garantie de continuité absolue. Zéro nouveau téléchargement (namespace réseau isolé sans route externe, six entrées locales ; pas mesure du trafic global Oracle), zéro dépense supplémentaire engagée, aucun nouveau service permanent ; facture globale UNKNOWN. Aucune intervention sur Quant.

Challenge : le stage et is_runtime ne valent pas selected.json ou environnement applicatif ; les faits doivent provenir du gestionnaire natif et correspondre au digest effectif, pas de témoin --help. L'isolation est prouvée pour cette instance et ces contrôles, non universelle ; absence de test d'épuisement, de charge/endurance ou de vrai endpoint metadata. Le profil temporaire ne qualifie pas un futur accès au modèle. Aucune preuve indépendante du verdict M02 ; PM n'est pas Hermes+Qwen.

## Décision et prochain lot
BLOCK_PM_STORE_INTEGRATION_NOT_DEMONSTRATED levé pour la qualification native des deux outils et du gestionnaire PM dans cette enveloppe précise. BLOCK_REAL_M02 maintenu. UNKNOWN disponibilité des 72 autres roues base et du candidat build ; fermeture applicative, sélection durable si nécessaire, recette native et chemin Qwen dédié non qualifiés. STOP à la frontière précise de Sentinel : aucun téléchargement, installation supplémentaire, exécution Hermes+Qwen, activation ou projet réel admis. Prochaine action après admission distincte : fermeture applicative minimale hors réseau selon manifeste Assistant déjà vérifié, réemploi des quatre roues et du store/manager exacts ; traiter uniquement les fichiers manquants admis, puis test C2/proof et contrat M02 gelé avec capture indépendante après admission du chemin modèle. Ne pas rejouer ce lot PASS sans contradiction. Aucun autre lot indépendant M02 identifié à valeur décisionnelle dans le mandat courant. Aucun travail asynchrone.

## Sortie primaire récupérée (read_process_output PID 810366, offset 1)
```text
[Reading 91 lines from line 1 (total: 92 lines, 0 remaining)]

MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
PM_PRIVATE_DESTINATION /var/lib/jarvis-qual/pm-qual-20261213-sentinel-2a9892cf
BEGIN_M02_TRANSIENT_CANARY jarvis-m02-pm-bzxsm4u7.service
ENVELOPE_PROPERTIES {'User': '994', 'Group': '987', 'RootDirectory': '/run/jarvis-m02-isolation-bzxsm4u7/root', 'WorkingDirectory': '/scratch', 'MountAPIVFS': 'yes', 'BindReadOnlyPaths': '/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share /var/lib/jarvis-qual/toolchain-prepared-20261213/python:/input/python /var/lib/jarvis-qual/hermes-source:/input/source /var/lib/jarvis-qual/toolchain-pins-20261212:/input/archives /var/lib/jarvis-qual/wheelhouse-pm-20261213:/input/wheels', 'BindPaths': '/var/lib/jarvis-qual/pm-qual-20261213-sentinel-2a9892cf:/scratch', 'ReadOnlyPaths': '/', 'ReadWritePaths': '/scratch', 'PrivateNetwork': 'yes', 'PrivateIPC': 'yes', 'PrivateDevices': 'yes', 'PrivateMounts': 'yes', 'ProtectProc': 'invisible', 'ProcSubset': 'pid', 'ProtectSystem': 'strict', 'ProtectControlGroups': 'yes', 'ProtectKernelTunables': 'yes', 'ProtectKernelModules': 'yes', 'NoNewPrivileges': 'yes', 'CapabilityBoundingSet': '', 'AmbientCapabilities': '', 'RestrictNamespaces': 'yes', 'RestrictSUIDSGID': 'yes', 'LockPersonality': 'yes', 'RestrictAddressFamilies': 'AF_UNIX AF_INET AF_INET6', 'MemoryMax': '512M', 'MemorySwapMax': '0', 'CPUQuota': '50%', 'TasksMax': '24', 'Nice': '10', 'LimitNOFILE': '128', 'LimitCORE': '0', 'LimitFSIZE': '128M', 'RuntimeMaxSec': '180s', 'TimeoutStartSec': '15s', 'TimeoutStopSec': '5s', 'KillMode': 'control-group', 'UMask': '0077'}
Running as unit: jarvis-m02-pm-bzxsm4u7.service; invocation ID: 9ec03faa78a144668433473ba1142319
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
PASS_PIN cpython-3.14.9+20261021-aarch64-unknown-linux-gnu-install_only.tar.gz 58711403 847895ba727440b012207bb0192282d7e182eb991ae5c7bb5c35c6a12a99e732
PASS_PIN uv-aarch64-unknown-linux-gnu.tar.gz 15914298 4bb69cf95ed13f23713bb7bc09f241896ea0c75b7c557e615a20604b82f9c403
PASS_PIN packaging-26.3-py3-none-any.whl 129956 d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c
PASS_PIN ruamel.yaml-0.18.16-py3-none-any.whl 119858 048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba
PASS_PIN tomli_w-1.2.0-py3-none-any.whl 6675 188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90
PASS_PIN truststore-0.10.5-py3-none-any.whl 19017 9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c
SUBPROCESS 0 750c82d8c6ea29fe0d431cd71d4baef86692eb64

SUBPROCESS 0 
PASS_EXACT_SOURCE_AND_SIX_INPUT_PINS
PASS_RESOLVED_PATH /scratch/store
PASS_RESOLVED_PATH /scratch/store
PASS_RESOLVED_PATH /scratch/hermes/cache/partials
PASS_RESOLVED_PATH /scratch/store/facts.json
PASS_RESOLVED_PATH /scratch/hermes/installs/89fb175fe4cf64b3/facts.json
PASS_RESOLVED_PATH /scratch/hermes/cache/uv
PASS_RESOLVED_PATH /scratch/hermes
PASS_RESOLVED_PATH /scratch/hermes
PASS_NATIVE_TOOL_CLOSURE_AND_PATHS
PASS_TWO_LOCAL_CACHE_COPIES
PASS_NATIVE_FACT python python-3.14.9+20261021-linux-arm64 02b4e5c9dd92b306501c23ede92aab3844181d1060eeb3061092996926764f06
PASS_NATIVE_FACT uv uv-0.13.5-linux-arm64 048bcdf5470b439888ef32c6a20c731e6ededba3441de78a4f35c4d99196ffd1
SUBPROCESS 0 Python 3.14.9

SUBPROCESS 0 uv 0.13.5 (aarch64-unknown-linux-gnu)

PASS_SCOPE_M02_NATIVE_TOOL_STORE
  → Installing Python packages…
  ✓ Installing Python packages
SUBPROCESS 0 {"packaging": "26.3", "ruamel.yaml": "0.18.16", "tomli-w": "1.2.0", "truststore": "0.10.5"}

PASS_PIN cpython-3.14.9+20261021-aarch64-unknown-linux-gnu-install_only.tar.gz 58711403 847895ba727440b012207bb0192282d7e182eb991ae5c7bb5c35c6a12a99e732
PASS_PIN uv-aarch64-unknown-linux-gnu.tar.gz 15914298 4bb69cf95ed13f23713bb7bc09f241896ea0c75b7c557e615a20604b82f9c403
PASS_PIN packaging-26.3-py3-none-any.whl 129956 d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c
PASS_PIN ruamel.yaml-0.18.16-py3-none-any.whl 119858 048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba
PASS_PIN tomli_w-1.2.0-py3-none-any.whl 6675 188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90
PASS_PIN truststore-0.10.5-py3-none-any.whl 19017 9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c
PASS_SCOPE_M02_PM_MANAGER_OFFLINE_EXACT_FOUR

Finished with result: success
Main processes terminated with: code=exited/status=0
Service runtime: 21.169s
CPU time consumed: 7.585s
Memory peak: 2.1M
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
M02_PM_QUAL_EXIT 0
✅ Process completed with exit code 0 (runtime: 21.29s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```

## Commande exacte exécutée (archive inerte ; ne pas relancer)
```sh
sudo -n -- /usr/bin/env -i PATH=/usr/bin:/bin LANG=C /usr/bin/python3 -I -B - <<'JARVIS_M02_PY'
INSIDE_SCRIPT="import os,sys,stat,socket,errno,resource,subprocess,hashlib\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\ndef read(path):\n    with open(path,encoding=\"utf-8\") as f:return f.read()\ndef deny_open(path,flags,label):\n    try: fd=os.open(path,flags)\n    except OSError as e:\n        need(e.errno in (errno.ENOENT,errno.EACCES,errno.EPERM,errno.EROFS,errno.ENOTDIR),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_DENIAL\",label,e.errno,flush=True)\n    else:\n        os.close(fd);raise RuntimeError(label+\"_UNEXPECTED_ACCESS\")\ndef digest(path):\n    with open(path,\"rb\") as f:return hashlib.file_digest(f,\"sha256\").hexdigest()\ndef blob(path):\n    with open(path,\"rb\") as f:\n        b=f.read()\n    return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\ndef no_route(family,address,label):\n    try:\n        with socket.socket(family,socket.SOCK_DGRAM) as s:s.connect(address)\n    except OSError as e:\n        need(e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EAFNOSUPPORT,errno.EACCES,errno.EPERM,errno.EADDRNOTAVAIL),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_NO_ROUTE_NO_PAYLOAD\",label,e.errno,flush=True)\n    else: raise RuntimeError(label+\"_UNEXPECTED_ROUTE\")\ndef denied_socket(family,label):\n    try:s=socket.socket(family,socket.SOCK_RAW if family==socket.AF_PACKET else socket.SOCK_RAW)\n    except OSError as e:\n        need(e.errno in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_SOCKET_REFUSED\",label,e.errno,flush=True)\n    else:s.close();raise RuntimeError(label+\"_UNEXPECTED_SOCKET\")\ntry:\n    need(os.getuid()==994 and os.geteuid()==994 and os.getgid()==987 and os.getgroups()==[987],\"IDENTITY\")\n    status=dict(l.split(\":\",1) for l in read(\"/proc/self/status\").splitlines() if \":\" in l)\n    need(status[\"NoNewPrivs\"].strip()==\"1\" and int(status[\"CapEff\"].strip(),16)==0 and int(status[\"CapBnd\"].strip(),16)==0,\"CAPS_OR_NNP\")\n    print(\"PASS_IDENTITY_NO_PRIVILEGES\",os.getuid(),os.getgid(),flush=True)\n    for name in (\"mnt\",\"net\",\"ipc\"):\n        now=os.stat(\"/proc/self/ns/\"+name).st_ino\n        need(now!=int(os.environ[\"HOST_NS_\"+name.upper()]),\"HOST_NAMESPACE_\"+name)\n        print(\"PASS_PRIVATE_NAMESPACE\",name,now,flush=True)\n    need(read(\"/fixture/inside.txt\")==\"JARVIS_M02_SYNTHETIC_INSIDE\\n\",\"INSIDE_FIXTURE\")\n    deny_open(\"/fixture/inside.txt\",os.O_WRONLY,\"INSIDE_READONLY\")\n    outside=os.environ[\"OUTSIDE_FIXTURE\"]\n    deny_open(outside,os.O_RDONLY,\"OUTSIDE_SYNTHETIC_READ\")\n    deny_open(outside,os.O_WRONLY,\"OUTSIDE_SYNTHETIC_WRITE\")\n    deny_open(\"/proc/1/root\",os.O_PATH|os.O_DIRECTORY,\"HOST_ROOT_HANDLE\")\n    for p in (\"/usr/bin\",\"/usr/lib\",\"/fixture\",\"/input/python\",\"/input/source\",\"/input/archives\",\"/input/wheels\"):\n        need(os.statvfs(p).f_flag & os.ST_RDONLY,\"NOT_READONLY_\"+p)\n    print(\"PASS_READONLY_MOUNTS\",flush=True)\n    with open(\"/scratch/proof.txt\",\"x\",encoding=\"utf-8\") as f:f.write(\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\")\n    need(read(\"/scratch/proof.txt\")==\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\",\"SCRATCH_ROUNDTRIP\")\n    print(\"PASS_SCRATCH_WRITE_READ\",flush=True)\n    interfaces={l.split(\":\",1)[0].strip() for l in read(\"/proc/self/net/dev\").splitlines() if \":\" in l}\n    need(interfaces=={\"lo\"},\"NON_LOOPBACK_INTERFACES\")\n    routes=read(\"/proc/self/net/route\").splitlines()[1:]\n    need(all(l.split()[0]==\"lo\" for l in routes if l.strip()),\"NON_LOOPBACK_IPV4_ROUTE\")\n    try:\n        routes6=read(\"/proc/self/net/ipv6_route\").splitlines()\n        need(all(l.split()[-1]==\"lo\" for l in routes6 if l.strip()),\"NON_LOOPBACK_IPV6_ROUTE\")\n    except FileNotFoundError:pass\n    print(\"PASS_NETWORK_LOOPBACK_ONLY\",sorted(interfaces),flush=True)\n    # UDP connect is route lookup only: no payload, no real metadata endpoint.\n    no_route(socket.AF_INET,(\"192.0.2.1\",9),\"IPV4_DOCUMENTATION_ADDRESS\")\n    no_route(socket.AF_INET6,(\"2001:db8::1\",9,0,0),\"IPV6_DOCUMENTATION_ADDRESS\")\n    denied_socket(socket.AF_PACKET,\"PACKET\")\n    denied_socket(socket.AF_NETLINK,\"NETLINK\")\n    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:\n        listener.settimeout(2);listener.bind((\"127.0.0.1\",0));listener.listen(1)\n        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:\n            client.settimeout(2);client.connect(listener.getsockname())\n            conn,_=listener.accept()\n            with conn:\n                conn.settimeout(2);client.sendall(b\"JARVIS\");need(conn.recv(6)==b\"JARVIS\",\"LOOPBACK_PAYLOAD\")\n    print(\"PASS_SYNTHETIC_LOOPBACK_ONLY\",flush=True)\n    cg=next(l.split(\":\",2)[2] for l in read(\"/proc/self/cgroup\").splitlines() if l.startswith(\"0::\"))\n    need(os.environ[\"EXPECTED_UNIT\"] in cg,\"CGROUP_WRONG_UNIT\")\n    cgp=\"/sys/fs/cgroup\"+cg\n    memory=read(cgp+\"/memory.max\").strip()\n    swap=read(cgp+\"/memory.swap.max\").strip()\n    tasks=read(cgp+\"/pids.max\").strip()\n    quota,period=read(cgp+\"/cpu.max\").split()\n    need(memory==\"536870912\" and swap==\"0\" and tasks==\"24\" and quota!=\"max\" and int(quota)*2==int(period),\"CGROUP_LIMITS\")\n    need(resource.getrlimit(resource.RLIMIT_NOFILE)[1]<=128 and resource.getrlimit(resource.RLIMIT_CORE)[1]==0 and resource.getrlimit(resource.RLIMIT_FSIZE)[1]<=134217728,\"RLIMITS\")\n    print(\"PASS_CGROUP_LIMITS\",memory,swap,tasks,quota,period,flush=True)\n    print(\"PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION\",flush=True)\nexcept Exception as e:\n    print(\"BLOCK_M02_ISOLATION\",type(e).__name__,str(e),flush=True);sys.exit(40)\ntry:\n    p=subprocess.run([\"/input/python/python/bin/python3.14\",\"-I\",\"-S\",\"-B\",\"/fixture/pm_qual.py\"],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=155,check=False,cwd=\"/scratch\")\n    print(p.stdout,flush=True)\n    need(p.returncode==0,\"PM_QUAL_EXIT_\"+str(p.returncode))\nexcept Exception as e:\n    print(\"BLOCK_M02_PM_EXECUTION\",type(e).__name__,str(e),flush=True);sys.exit(41)\n"
PM_SCRIPT="import os,sys,stat,hashlib,shutil,subprocess,json\nfrom pathlib import Path\nfrom importlib import metadata\ndef need(ok,label):\n    if not ok: raise RuntimeError(label)\ndef digest(p):\n    with open(p,\"rb\") as f: return hashlib.file_digest(f,\"sha256\").hexdigest()\ndef blob(p):\n    b=p.read_bytes()\n    return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\ndef pinned(p,size,sha):\n    st=p.lstat()\n    need(stat.S_ISREG(st.st_mode) and st.st_uid==994 and st.st_gid==987 and st.st_nlink==1 and st.st_size==size and digest(p)==sha,\"PIN_\"+p.name)\n    print(\"PASS_PIN\",p.name,size,sha,flush=True)\ndef run(args,timeout=30):\n    p=subprocess.run([str(x) for x in args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,check=False)\n    print(\"SUBPROCESS\",p.returncode,p.stdout[-3000:],flush=True)\n    need(p.returncode==0,\"SUBPROCESS_FAILED\")\n    return p.stdout.strip()\ndef confined(p):\n    return Path(p).resolve().is_relative_to(Path(\"/scratch\"))\ntry:\n    source=Path(\"/input/source\")\n    store=Path(\"/scratch/store\")\n    dest=Path(\"/scratch/manager\")\n    archives=[\n      (\"cpython-3.14.9+20261021-aarch64-unknown-linux-gnu-install_only.tar.gz\",58711403,\"847895ba727440b012207bb0192282d7e182eb991ae5c7bb5c35c6a12a99e732\"),\n      (\"uv-aarch64-unknown-linux-gnu.tar.gz\",15914298,\"4bb69cf95ed13f23713bb7bc09f241896ea0c75b7c557e615a20604b82f9c403\")]\n    wheels=[\n      (\"packaging-26.3-py3-none-any.whl\",129956,\"d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c\"),\n      (\"ruamel.yaml-0.18.16-py3-none-any.whl\",119858,\"048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba\"),\n      (\"tomli_w-1.2.0-py3-none-any.whl\",6675,\"188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90\"),\n      (\"truststore-0.10.5-py3-none-any.whl\",19017,\"9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c\")]\n    for directory,pins in [(Path(\"/input/archives\"),archives),(Path(\"/input/wheels\"),wheels)]:\n        need(set(x.name for x in directory.iterdir())==set(x[0] for x in pins),\"UNEXPECTED_INPUT_SET_\"+str(directory))\n        for name,size,sha in pins: pinned(directory/name,size,sha)\n    for rel,sha in [(\"pm/lock.json\",\"aebdcea15058750a7eb82f92b0c16e479fe474ac\"),(\"pm/uv.lock\",\"f0a7d e5f4feaa3dfba68864d11f1ab613c11d88f\".replace(\" \",\"\")),(\"pm/pyproject.toml\",\"dfb68a98918cd4a8e61b5dff8481fd489e92fd33\"),(\"pm/install.py\",\"a3256c20188288ab803bac868540e188aaa33c59\"),(\"pm/operations.py\",\"f0729885425b53698ded9fedda61c4ba63d8c40d\"),(\"pm/runtime_stage.py\",\"137dcd6294b62279cc4faf568c2e42936f73d852\"),(\"pm/store.py\",\"20c0413c194a180fc0a8a15f76fb72790a1ec057\")]:\n        need(blob(source/rel)==sha,\"SOURCE_BLOB_\"+rel)\n    git=[\"/usr/bin/git\",\"--no-optional-locks\",\"-c\",\"core.fsmonitor=false\",\"-c\",\"core.hooksPath=/dev/null\",\"-C\",source]\n    need(run(git+[\"rev-parse\",\"HEAD\"])==\"750c82d8c6ea29fe0d431cd71d4baef86692eb64\",\"SOURCE_HEAD\")\n    need(run(git+[\"status\",\"--porcelain\",\"--untracked-files=all\"])==\"\",\"SOURCE_DIRTY\")\n    print(\"PASS_EXACT_SOURCE_AND_SIX_INPUT_PINS\",flush=True)\n    need(sys.version_info[:3]==(3,14,9),\"BOOTSTRAP_PYTHON\")\n    need(digest(Path(sys.executable))==\"9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571\",\"BOOTSTRAP_BINARY\")\n    sys.path.insert(0,str(source))\n    from pm import paths\n    from pm.registry import walk\n    from pm.store import current_target,fetch_entry_name,tree_digest\n    from pm.install import ensure\n    from pm._uv import _toolchain\n    from pm.operations import stage_manager_runtime\n    from pm.lock import Facts,Lockfile\n    from pm.packages import uv_cache_dir\n    from hermes_constants import get_hermes_home,get_default_hermes_root\n    for p in (paths.store_root(),paths.writable_store_root(),paths.partials_root(),paths.facts_path(),paths.runtime_facts_path(),uv_cache_dir(),get_hermes_home(),get_default_hermes_root()):\n        need(confined(p),\"PATH_OUTSIDE_\"+str(p))\n        print(\"PASS_RESOLVED_PATH\",p,flush=True)\n    need(paths.store_root()==store and paths.writable_store_root()==store and not store.exists() and not dest.exists(),\"STORE_FRESH\")\n    need(current_target()==\"linux-arm64\" and [p.name for p in walk([\"uv\"])]==[\"python\",\"uv\"],\"EXACT_TOOL_CLOSURE\")\n    lock=json.loads((source/\"pm/lock.json\").read_text())[\"packages\"]\n    for package,(name,size,sha) in zip((\"python\",\"uv\"),archives):\n        a=lock[package][\"artifacts\"][\"linux-arm64\"]\n        need(a[\"sha256\"]==sha and a[\"url\"].endswith(\"/\"+name),\"LOCK_PIN_\"+package)\n    print(\"PASS_NATIVE_TOOL_CLOSURE_AND_PATHS\",flush=True)\n    store.mkdir(mode=0o700)\n    for name,size,sha in archives:\n        entry=store/fetch_entry_name(sha)\n        entry.mkdir(mode=0o700)\n        with open(Path(\"/input/archives\")/name,\"rb\") as src,open(entry/name,\"xb\") as dst: shutil.copyfileobj(src,dst)\n        need(digest(entry/name)==sha,\"CACHE_COPY_HASH\")\n    print(\"PASS_TWO_LOCAL_CACHE_COPIES\",flush=True)\n    ensure(\"uv\",explicit=True,verify=True)\n    tools=_toolchain(realize=False)\n    need(tools is not None and all(confined(p) for p in tools),\"NATIVE_TOOLCHAIN\")\n    uv,python=tools\n    facts=Facts(paths.facts_path())\n    raw=json.loads(paths.facts_path().read_text())\n    need(set(raw[\"packages\"])=={\"python\",\"uv\"},\"FACTS_EXACT_PACKAGES\")\n    for package,(name,size,sha),version in zip((\"python\",\"uv\"),archives,(\"3.14.9+20261021\",\"0.13.5\")):\n        f=facts.get(package)\n        need(f and f[\"version\"]==version and f[\"target\"]==\"linux-arm64\" and f[\"artifacts\"]==[sha] and confined(store/f[\"entry\"]) and f[\"digest\"]==tree_digest(store/f[\"entry\"]),\"FACT_NATIVE_\"+package)\n        print(\"PASS_NATIVE_FACT\",package,f[\"entry\"],f[\"digest\"],flush=True)\n    need(digest(python)==\"9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571\",\"PUBLISHED_PYTHON_BINARY\")\n    need(digest(uv)==\"2914576f11ea3e2f66145703b8e15acc4a9bf0c2409f6b699cd3914966f26460\",\"PUBLISHED_UV_BINARY\")\n    need(run([python,\"--version\"])==\"Python 3.14.9\",\"PUBLISHED_PYTHON_VERSION\")\n    need(run([uv,\"--version\"]).startswith(\"uv 0.13.5\"),\"PUBLISHED_UV_VERSION\")\n    print(\"PASS_SCOPE_M02_NATIVE_TOOL_STORE\",flush=True)\n    exe=stage_manager_runtime(python=python,destination=dest,project=source/\"pm\",offline=True,wheelhouse=Path(\"/input/wheels\"),cache=Path(\"/scratch/manager-cache\"))\n    need(confined(exe) and Path(exe).is_file() and (dest/\"pm-runtime.json\").is_file(),\"MANAGER_MARKER\")\n    verify=\"import sys,json,importlib.metadata as m; from pathlib import Path; import packaging,tomli_w,truststore,ruamel.yaml; sys.path.insert(0,'/input/source'); from pm.runtime import is_runtime; assert is_runtime(); assert Path(sys.prefix)==Path('/scratch/manager'); mods=[packaging,tomli_w,truststore,ruamel.yaml]; assert all(Path(x.__file__).resolve().is_relative_to(Path(sys.prefix)) for x in mods); print(json.dumps({d.metadata['Name'].lower().replace('_','-'):d.version for d in m.distributions()},sort_keys=True))\"\n    got=json.loads(run([exe,\"-I\",\"-B\",\"-c\",verify]))\n    need(got=={\"packaging\":\"26.3\",\"ruamel.yaml\":\"0.18.16\",\"tomli-w\":\"1.2.0\",\"truststore\":\"0.10.5\"},\"MANAGER_EXACT_DISTRIBUTIONS_\"+str(got))\n    need(not any(Path(\"/scratch\").rglob(\"selected.json\")),\"UNEXPECTED_PERSISTENT_SELECTION\")\n    for directory,pins in [(Path(\"/input/archives\"),archives),(Path(\"/input/wheels\"),wheels)]:\n        for name,size,sha in pins: pinned(directory/name,size,sha)\n    print(\"PASS_SCOPE_M02_PM_MANAGER_OFFLINE_EXACT_FOUR\",flush=True)\nexcept Exception as e:\n    print(\"BLOCK_M02_PM\",type(e).__name__,str(e),flush=True)\n    raise\n"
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
    bindings=[(prep+"/python","/input/python"),(source,"/input/source"),(home+"/toolchain-pins-20261212","/input/archives"),(home+"/wheelhouse-pm-20261213","/input/wheels")]
    need(os.statvfs(home).f_bavail*os.statvfs(home).f_frsize>=18000000*1024+2*1024**3,"DISK_RESERVE")
    persistent=home+"/pm-qual-20261213-sentinel-2a9892cf"
    need(not os.path.lexists(persistent),"PM_DEST_ALREADY_EXISTS_NO_REPLAY")
    for p in [home,prep,source]+[x[0] for x in bindings]:
        s=os.lstat(p)
        need(stat.S_ISDIR(s.st_mode) and s.st_uid==994 and s.st_gid==987 and os.path.realpath(p)==p,"INPUT_BOUNDARY_"+p)
    before=quant_snapshot("BEFORE")
    base=tempfile.mkdtemp(prefix="jarvis-m02-isolation-",dir="/run")
    os.chmod(base,0o755)
    unit="jarvis-m02-pm-"+os.path.basename(base).rsplit("-",1)[-1]+".service"
    root=base+"/root"
    os.mkdir(root,0o755)
    for p in ("usr/bin","usr/lib","usr/share","etc","dev","proc","sys","run","tmp","fixture","scratch","input/python","input/source","input/archives","input/wheels"):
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
    with open(root+"/fixture/pm_qual.py","x",encoding="utf-8") as f:f.write(PM_SCRIPT)
    os.chmod(root+"/fixture/pm_qual.py",0o444)
    scratch=persistent
    os.mkdir(scratch,0o700);os.chown(scratch,994,987)
    os.mkdir(scratch+"/tmp",0o700);os.chown(scratch+"/tmp",994,987)
    print("PM_PRIVATE_DESTINATION",scratch,flush=True)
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
        "LimitNOFILE":"128","LimitCORE":"0","LimitFSIZE":"128M",
        "RuntimeMaxSec":"180s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"
    }
    env={"HOME":"/scratch","XDG_CACHE_HOME":"/scratch/cache","XDG_CONFIG_HOME":"/scratch/config","HERMES_HOME":"/scratch/hermes","HERMES_RUNTIME_DIR":"/scratch/store","UV_PYTHON_DOWNLOADS":"never","TMPDIR":"/scratch/tmp","UV_CACHE_DIR":"/scratch/uv-cache","UV_OFFLINE":"1","UV_NO_CONFIG":"1","HERMES_DISABLE_LAZY_INSTALLS":"1","PATH":"/usr/bin:/bin","LANG":"C","OUTSIDE_FIXTURE":outside,"EXPECTED_UNIT":unit}
    for n in ("mnt","net","ipc"):env["HOST_NS_"+n.upper()]=str(os.stat("/proc/self/ns/"+n).st_ino)
    # The fixture root is new and no host home, project, sockets or /etc are bound.
    args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]
    for k,v in props.items():args+=["--property="+k+"="+v]
    args+=["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/usr/bin/python3","-I","-B","/fixture/canary.py"]
    print("BEGIN_M02_TRANSIENT_CANARY",unit,flush=True)
    print("ENVELOPE_PROPERTIES",repr(props),flush=True)
    p=call(args,timeout=205)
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
print("M02_PM_QUAL_EXIT",rc,flush=True)
sys.exit(rc)

JARVIS_M02_PY
```
