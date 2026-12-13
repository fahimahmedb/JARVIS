# M03 — déport synthétique réel Mac et deux AMD — 2026-12-13

Reprise main 688d72799f5826c8018f45ef482e84282e180415, ETAT 1c128bded6148743a7d2a496dcfd8260af9ddfbb, branche Architecte 55d35a96da4adf099798b592f81021979e121e7f. Reçu route AMD blob 1879e0d85f414b2df32fda1cb2675863274eefed relu. Mandat ressources distribuées 35bc114d3f9a5f01dda3ac214353ab773109289d : ARM prioritaire M02, Mac facultatif en production, OWNER demande expressément inclusion Mac dans les tests. Aucun lancement de modèle ni calcul lourd ARM.

## Réemploi et exécution

Quatre fichiers existants lus au main de reprise et empreintes Git recalculées sur chaque cible avant et après essai : restore_preflight.py 2be496dd413c677ced6d882f6deb60034e359b8e, test_restore_preflight.py 1d453292d29ad20686c5549e90893dccefef1a6c, native_excerpt.py bd2556cfa42ddfe6f66011438f5d6a49beb146ed, pilot_demo.py f7dd9d3a7bb809332fb41f13d3c6399309862247. Aucun changement de ces fichiers. Exécution Python locale sur Mac et deux SSH OWNER existants en parallèle, options strictes (BatchMode, IdentitiesOnly, IdentityAgent=none, StrictHostKeyChecking=yes, UpdateHostKeys=no, ForwardAgent=no, ClearAllForwardings=yes, ControlMaster=no, ControlPath=none, sans mot de passe). Code et fixtures exclusivement JARVIS synthétiques, envoyés via stdin ; scratch temporaire propre sur chaque cible, délai subprocess 25 s, délai client 40 s, aucun dépôt réel, aucun téléchargement, installation, service ou nouvelle autorisation. Pas de garantie sandbox OS de ces processus opérateur.

| Cible | Python / UID / PID | Wall s | CPU enfants s | RSS max enfant octets | Résultat |
|---|---|---:|---:|---:|---|
| AMD01 | 3.12.3 / 1001 / 6183 | 0.470027 | 0.344742 | 22573056 | 3/3 |
| AMD02 | 3.12.3 / 1001 / 5913 | 0.493711 | 0.367982 | 22663168 | 3/3 |
| Mac | 3.13.7 / 501 / 26281 | 0.763106 | 0.607507 | 19456000 | 3/3 |

Premier orchestrateur Mac PID26258 : deux AMD exit0, Mac RED exit1, clean BLOCK ATTACHMENT_PATH_OR_FILE_INVALID:1. Cause reproductible cohérente avec racine temporaire Mac non canonique (/var symlink) ; correction minimale du lanceur uniquement : resolve() de scratch et TMPDIR canonique transmis au pilote, aucune baisse du contrôle de chemin ni modification comparateur. Mac PID26281 TEMP_ROOT_CANONICALIZED True puis PASS_SCOPE_M03_MAC_AMD_OFFLOAD_PARITY. AMD non rejoués. Scratch absent après exécution réussie sur les trois machines ; quatre blobs préservés 4/4 sur chacune. Temps wall de traitement local au worker, pas délai de transfert SSH ; RSS enfants, pas pic global. Trois résultats identiques SHA256 a6bdefaafb29cc187d0c57337f422689132f4f86a488fff994faf5c6bd2b9786, sérialisation JSON sort_keys=True,separators=(",",":"). Cas exacts (communs) :
```json
[{"exit":0,"issues":[],"reconcile_task_ids":[],"resume_authorized":false,"runs":1,"scenario":"clean","tasks":4,"verdict":"CLEAR_COMPARISON_ONLY"},{"exit":2,"issues":[],"reconcile_task_ids":["new"],"resume_authorized":false,"runs":2,"scenario":"interrupted","tasks":4,"verdict":"BLOCK"},{"exit":2,"issues":["ATTACHMENT_BYTES_CHANGED:1"],"reconcile_task_ids":[],"resume_authorized":false,"runs":1,"scenario":"tampered","tasks":4,"verdict":"BLOCK"}]
```

## Frontières restantes

ARM PID833203 : jarvis-qual UID994/GID987 /var/lib/jarvis-qual ; accès métadonnées .ssh refusé EACCES depuis ubuntu ; jarvis absent. Ne pas contourner ce refus. AMD01/02 : getpwnam jarvis et jarvis-qual absents dans rapports PID6183/5913 ; ne prouve pas absence de toute autre identité dédiée. Authentification autonome ARM/JARVIS→AMD NON_EXECUTED, BLOCK_M03_AMD_JARVIS_AUTH maintenu. Connexion opérateur Mac→AMD prouvée, pas de qualification transport produit, aucun agent forwarding, clé privée OWNER restée sur Mac.

Lot distinct proposé : couper réellement une connexion SSH vers un processus synthétique borné et constater sa disparition à distance. Appel outil bloqué par contrôle de sécurité avant résultat d'exécution ; aucun PID ni observation distante, BLOCK_M03_DISCONNECT_TEST_TOOL_REFUSAL, NON_EXECUTED, ne pas relancer sous forme équivalente. Pas de revendication STOP distant ou reprise après rupture.

Décision : PASS_SCOPE_M03_MAC_AMD_OFFLOAD_PARITY (portabilité et égalité des résultats sur trois cibles, 3 scénarios chacun, pas neuf exigences distinctes). Déport DEV via Mac utilisable, Mac inclus dans les essais ; pas de dépendance cible permanente. Prochain geste : identifier une liaison de service non privilégiée préexistante effectivement admise M01/OWNER, sans transférer clé privée OWNER ni ajouter de droits implicitement ; puis essai de transport privé ARM→AMD et contrôle d'arrêt/reprise dans une voie autorisée. Réutiliser le comparateur existant, aucun deuxième ordonnanceur. M02 prioritaire, aucune promotion. Aucun accès Quant, état Quant non remesuré ; aucun coût additionnel engagé, facture globale non vérifiée. Aucune modification ETAT/mandat, aucun déploiement.