# COORDINATEUR — M02 préflight chemin modèle dédié JARVIS — 2026-12-13

Admission OWNER relayée chat 02h04 Paris puis continuation : essai synthétique Hermes+Qwen seulement si transitoire, réversible, sans coût additionnel, Oracle Always Free existant, chemin modèle JARVIS déjà disponible isolé autorisé ; aucun accès/effet Quant ou autre projet, nouveau droit, service persistant, exposition publique, transfert externe, modification protection, contournement validation. Témoin natif Hermes indépendant PASS PID812012 exit0, reçu f84685a68100b56032246d6fde8055e69ad497ec. Aucun rejeu PM, app ni Hermes.

## Preuves et exécution
Reçu Qwen P0 historique 14f663062c3fbe3deb01330ad0488bdfccf958cc blob 5854d362bf607ea868c661609a564bab38633327 : unité temporaire arrêtée, Quant restauré, pas endpoint actif ni egress effectif démontré. Script exact deploy/hermes/oracle_qwen_repair.sh @ 3fa274c2ec0a8a22517db41e5d2115d16816a8ea blob 89c883e4f24b48393aaa50b48f14a48b9de6b102 : poids historique /home/ubuntu/jarvis-reuse.pj6wmLVd/models/Qwen3.5-4B-Q4_K_M.gguf, owner ubuntu mode600 selon ancien contrôle, archive et serveur sous ubuntu ; script exige stop Quant modèle/timer et MemAvailable >=9437184 Kio avant démarrage, mémoire cgroup 8 Gio, ctx65536. Ce script n'est pas admissible dans la nouvelle frontière ; aucune exécution, ni stat de poids historique, ni ouverture de port/endpoint ni lecture Quant. L'existence historique n'établit pas accès actuel de jarvis-qual, isolation ou capacité de coexistence.

Contrôle direct borné sous jarvis-qual 994/987 sans groupe additionnel, appareil 8ceea4d9-4c05-4e47-8030-07f293642676, historique 12/13/2026, 01:08:06 UTC, PID812100 exit0, HOME privé réel mode0700. 10 entrées racine, toutes dossiers dédiés connus (source, caches roues, préparations outillage, essais app/PM). Aucun fichier modèle à la racine ni répertoire de nom qwen/model/llama/inference, aucun candidat GGUF ou llama-server dans cette recherche bornée. Aucun balayage des autres projets, caches globaux, homes tiers, aucun lien suivi ; pas de claim absence exhaustive hors emplacements contrôlés. /proc/meminfo hôte uniquement : MemTotal 12211460 Kio, MemAvailable 8692076 Kio, inférieur de 745108 Kio au seuil historique 9437184. Observation ponctuelle, pas preuve d'impossibilité universelle ni dimensionnement d'une autre configuration. Aucune commande Quant, aucune mutation, aucun code modèle exécuté, aucun téléchargement. PASS_SCOPE_M02_DEDICATED_MODEL_PATH_PREFLIGHT signifie contrôle exécuté, pas admission modèle.

## Décision
BLOCK_M02_DEDICATED_MODEL_PATH_NOT_PROVEN : chemin modèle utilisable avec identité, droits et isolation déjà acquis non démontré. BLOCK_M02_MODEL_COEXISTENCE_NOT_PROVEN : seuil historique non atteint et historique dépend d'une interruption Quant expressément exclue. Ne pas assouplir critère ou protections, réutiliser endpoint Quant, déplacer/ouvrir les poids en root, modifier propriétaire/mode ou supposer ressources disponibles. Une configuration plus petite n'est pas qualifiée et ne remplace pas automatiquement le contrat contexte. BLOCK_REAL_M02 maintenu, C2/proof et verdict couple non exécutés. Témoin Hermes indépendant acquis ; aucun autre lot indépendant du mandat 02h04 à valeur décisionnelle identifié. Prochain geste discriminant : disposer d'un chemin modèle JARVIS dédié effectivement accessible sous identité autorisée, isolé et dimensionné sans impact Quant ; alors exécuter C2/proof synthétique avec collecteur original, pas le canari P0 déjà PASS. Pas de demande d'accord de routine, pas de nouveau droit implicite, pas de travail asynchrone.

## Sortie primaire
```text
[Reading 13 lines from line 1 (total: 14 lines, 0 remaining)]

JARVIS_TOP app-qual-20261213-0152-r2 DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP app-qual-20261213-0152-r3 DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP app-qual-20261213-0152-r4 DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP hermes-source DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP pm-qual-20261213-sentinel-2a9892cf DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP toolchain-pins-20261212 DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP toolchain-prepared-20261213 DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP wheelhouse-app-20261213-0152 DIR UID 994 GID 987 MODE 0o700
JARVIS_TOP wheelhouse-pm-20261213 DIR UID 994 GID 987 MODE 0o700
MODEL_CANDIDATES_BOUNDED [] ENTRIES 0
HOST_MEMORY_ONLY {'MemTotal': '12211460 kB', 'MemAvailable': '8692076 kB'}
PASS_SCOPE_M02_DEDICATED_MODEL_PATH_PREFLIGHT
M02_MODEL_PREFLIGHT_EXIT 0
✅ Process completed with exit code 0 (runtime: 0.05s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```

## Commande exacte exécutée (archive inerte ; ne pas relancer)
```sh
sudo -n -u jarvis-qual -- /usr/bin/env -i HOME=/var/lib/jarvis-qual PATH=/usr/bin:/bin LANG=C /usr/bin/timeout 15 /usr/bin/python3 -I -B - <<'PY'
import os,stat
from pathlib import Path
p=Path('/var/lib/jarvis-qual')
assert (os.getuid(),os.getgid(),os.getgroups())==(994,987,[987])
s=p.lstat()
assert p.resolve()==p and stat.S_ISDIR(s.st_mode) and s.st_uid==994 and s.st_gid==987 and stat.S_IMODE(s.st_mode)==0o700
entries=list(os.scandir(p))
assert len(entries)<=64
for e in sorted(entries,key=lambda x:x.name):
    s=e.stat(follow_symlinks=False)
    print("JARVIS_TOP",e.name,"DIR" if stat.S_ISDIR(s.st_mode) else "REG" if stat.S_ISREG(s.st_mode) else "OTHER","UID",s.st_uid,"GID",s.st_gid,"MODE",oct(stat.S_IMODE(s.st_mode)))
# Inspect only model/runtime-named directories in this dedicated home, not caches of other projects.
candidates=[];count=0
for e in entries:
    if stat.S_ISLNK(e.stat(follow_symlinks=False).st_mode):continue
    if e.is_file(follow_symlinks=False) and (e.name.lower().endswith(".gguf") or e.name=="llama-server"):
        candidates.append(str(Path(e.path).relative_to(p)))
    if not e.is_dir(follow_symlinks=False) or not any(k in e.name.lower() for k in ("qwen","model","llama","inference")):continue
    for root,dirs,files in os.walk(e.path,followlinks=False):
        depth=len(Path(root).relative_to(p).parts)
        dirs[:]=[d for d in dirs if not Path(root,d).is_symlink() and depth<4]
        count+=len(dirs)+len(files)
        assert count<=512
        for f in files:
            x=Path(root,f)
            if (f.lower().endswith(".gguf") or f=="llama-server") and x.is_file() and not x.is_symlink() and x.resolve().is_relative_to(p):
                candidates.append(str(x.relative_to(p)))
print("MODEL_CANDIDATES_BOUNDED",sorted(candidates),"ENTRIES",count)
with open("/proc/meminfo") as f:
    lines={a.split(":",1)[0]:a.split(":",1)[1].strip() for a in f if a.startswith(("MemTotal:","MemAvailable:"))}
print("HOST_MEMORY_ONLY",lines)
print("PASS_SCOPE_M02_DEDICATED_MODEL_PATH_PREFLIGHT")
PY
rc=$?; echo M02_MODEL_PREFLIGHT_EXIT "$rc"; exit "$rc"
```
