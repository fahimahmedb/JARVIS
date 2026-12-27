# M02 — revue statique du candidat C2 exact (15/12/2026)

Statut : **BLOCK_C2_ROOT_AUTHORITY_UNAVAILABLE** ; **C2 NON_EXECUTED**. Revue statique et préflight en lecture seule uniquement. Aucun sudo effectif, aucun staging, aucune copie, aucune unité, aucun modèle.

## Autorité et critères canoniques

- `AGENTS.md` main blob `60aacdfab4617ce65fbb07360c2ab221e604d411` : la décision OWNER du 15/12 supprime le préalable organisationnel de preuve globale d'impossibilité de double départ ; elle conserve les critères techniques/scientifiques C2, les protections et les droits effectifs. L'annonce coordonne mais ne constitue pas un verrou.
- Reçu M02 de la voie Qwen dédiée blob `6984b2c9158d5ba76cbbc31d2cc7036fbc4c8508` : `BLOCK_REAL_M02` reste ouvert ; le prochain raccord exige Hermes+Qwen et une capture indépendante détachée avec le collecteur QA original. Le chat synthétique seul ne suffit pas.
- Décision OWNER de cession/titulaire unique : commentaire [#7679005792](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7679005792). La vieille condition organisationnelle de double-start ne doit plus être répétée comme gate abstrait ; les protections et permissions concrètes restent applicables.

## Réconciliation canonique supplémentaire

- Main courant : `27d60dcce2c0a4f4afa96545ba00e8e82084d222`, `ETAT.md` blob `bfc8c459a7c7f6f5a6b9ceffb4f744523af099ae`. Le statut M02 confirme C2 `NON_EXECUTED` et `PARK_C2_EVALUATOR_REPAIR` jusqu'à un lot ultérieur distinct et admis ; aucun modèle/runtime lancé. La revue statique officielle de l'évaluateur est le reçu blob `034feca8dc937f33d9379820300d92669bab980e`.

## Candidat exact relu

- Git blob : `88245cffa2522901ce25c4199c18b7e1ef5c199f`.
- SHA256 enregistré par OWNER : `07b788a7e2fdc4949e86fd41fb7520cdb251c8bcc1b01f09d8928ef434a64f81`.
- Le script exige `os.geteuid() == 0` au préflight (ligne 80) et lance une unité systemd transitoire.
- L'exécution du collector `capture_first_real.py` est appelée par le `DEV_SCRIPT` via `runpy.run_path` dans le même `RootDirectory`/unité transitoire. Le bundle est copié/validé après coup par le script extérieur ; cela ne démontre pas à lui seul une capture indépendante détachée telle qu'exigée par le reçu M02.
- Le script construit localement son objet `qa-admission.json` avec `approved: true` et son `qa-detached.json` (lignes 171–185). Ces fichiers sont des marqueurs du harnais générés par le candidat ; ils ne constituent pas une preuve indépendante de l'admission OWNER, laquelle doit rester l'autorité séparée.

## Préflight réel en lecture seule

- 15/12/2026 14:56:57Z : UID 1001, `MemAvailable=11053592 kB` (seuil historique 10485760 kB), disque `/var/tmp` 40621961216 B disponibles ; aucun processus/session M02/M03 observé.
- 15/12/2026 15:09:54Z : UID 1001 (`ubuntu`), `ps -u 994` vide ; aucune unité active/activante/désactivante `jarvis-*.service` ou `quant-*.service/timer` ; `quant-local-model.service` et `quant-research-worker-v2.timer` inactifs/désactivés ; `/var/tmp` et `/var/lib/jarvis-qual` rapportent 40621940736 B disponibles sur le même FS.
- Seuil disque du candidat calculé à partir de ses constantes : 24156209421 B ; marge observée au second relevé : 16465731315 B.
- `sudo -n -l /usr/bin/python3` retourne `sudo: a password is required`. Le processus connecté reste UID 1001 ; aucune élévation tentée et aucun secret demandé.
- Les relevés sont ponctuels ; ils ne prouvent pas une quiescence globale ni un verrou dur. Ils ne réservent pas le créneau.

## Décision

Le vieux blocage organisationnel `BLOCK_M02_DOUBLE_START_EXCLUSION` est supersédé par la décision OWNER du 15/12 et n'est pas invoqué ici. Le blocage effectif actuel est l'autorité root exigée par le candidat alors que le droit sudo non interactif n'est pas disponible. Le candidat ne peut pas être exécuté dans les permissions observées. La capture indépendante détachée reste en outre non démontrée par la construction actuelle. C2 demeure gelée et NON_EXECUTED ; ne pas contourner par mot de passe, sudo, changement de droits, autre compte, nouveau connecteur ou réécriture du candidat.

Aucun accès projet réel, aucune modification Quant, aucun STOP levé, aucune permission nouvelle, aucun coût, aucun modèle, aucun staging, aucun claim, aucune modification main/ETAT. Prochain geste : PARK C2 jusqu'à admission technique effective dans les droits existants et satisfaction de la capture indépendante ; poursuivre les lots DEV indépendants qui n'en dépendent pas.