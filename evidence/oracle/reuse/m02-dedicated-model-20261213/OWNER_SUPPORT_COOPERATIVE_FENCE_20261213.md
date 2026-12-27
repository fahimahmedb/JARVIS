# M02 — appui DEV : exclusion coopérative des lanceurs historiques

## Résultat et sujet exact
13 décembre 2026. Main 2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab. C2 gelée 88245cffa2522901ce25c4199c18b7e1ef5c199f, SHA256 07b788a7e2fdc4949e86fd41fb7520cdb251c8bcc1b01f09d8928ef434a64f81 : intacte, NON_EXECUTED. Appui sur la branche existante, aucun nouveau titulaire, aucun changement de permissions ni d'hôte.

M01 7679193170/7679243573 : identité ubuntu/sudo NOPASSWD ALL partagée. Une frontière contre un ancien appel root arbitraire n'est pas démontrée. M02 7679042632/7679197305 : race avant copie. Les lots anciens connus sont rapportés terminaux ; impossibilité d'une nouvelle invocation privilégiée UNKNOWN.

Nouvelle observation utile : cinq blobs exacts partagent les mêmes trois lignes initiales (L2–4), avant la copie synchrone et avant la création de l'unité de travail :
- 88245cffa2522901ce25c4199c18b7e1ef5c199f
- c21c5b0cddbd2225f3b0d49c4092d7b609271023
- fe0ff72c05312a0039f292ef590939bd7f9afc57
- 71d3825b73fb918b298e1b407f1843d7d27dcca5 (ancien commit 3ae75f44fffb669393253b4eebd1022dc8add0f3, ce dernier est un commit et non un blob)
- 562a7860cd4fbadc192f9eaec4becd08a4b4dd62

Égalité exacte des lignes constatée sur les cinq fetches. Tous vérifient ps UID994 et systemctl list-units jarvis-*.service en état active/activating/deactivating avant la copie. Le nom fixe jarvis-m02-c2-exclusive.service entre dans le filtre existant. Tous les cinq utilisent ensuite un Python root et une copie synchrone ; répertoires m02-input-* et jarvis-m02-isolation-*. Cela ne recense pas tous les anciens appels privilégiés possibles.

## Correction préparatoire, pas active
cooperative_fence_dev.py blob c9057a78b480550d27ad9210dc0db1e30a92344a, SHA256 d3da247d2646319f913376181c57be383685890f537ab2fd6b7bf862187e36b0, commit 25e49c1bab558e4694791cfa36517a2661fa8b7b.

Proposition à challenger par M01/M02 : si la frontière recherchée porte sur les lanceurs historiques coopératifs effectivement recensés et la cessation opérationnelle des anciens agents, une unité fixe systemd visible AVANT la copie peut réutiliser leurs propres gardes, contrairement à un flock ajouté au seul nouveau lanceur. Le futur wrapper doit être le MainPID de cette unité et vérifier l'identité de son cgroup et InvocationID, avec uniquement sa propre unité exemptée du contrôle. Détecter un préparateur qui aurait franchi l'ancienne garde AVANT l'apparition de l'unité par census conservateur des Python root (aucun allowlist implicite) et vérifier les unités/UID994/scratch antérieurs avant effet. Recontrôler l'identité et l'état après le census. Conserver la garde pendant toute la copie, le runtime et le nettoyage ; traiter arrêt/crash, état résiduel, collision et disponibilité du nom fixe. Ne pas arrêter un processus étranger et ne supprimer aucun scratch inconnu. Ne pas relâcher la réserve, modifier les scripts embarqués, les pins, les contrôles d'isolation, le collecteur C2 ou ses critères.

Ce fichier n'est pas un lanceur : il contient uniquement prédicat de décision et census candidat, sans installation, sans collecteur réel systemd, sans transformation du wrapper C2, sans changement de droits. Il ne rend pas les anciennes autorités sudo techniquement incapables de contourner la garde. Son invocation directe ne lance que des tests locaux. La validation de la frontière commune requiert une preuve réelle distincte ; si le scope exige résistance à root arbitraire, PARK ce candidat et conserver BLOCK.

## Tests réels et challenge
Conteneur local Linux, UID0 local, aucun accès Oracle/Mac/AMD. python3 -I -B cooperative_fence_dev.py, PID439, Python3.13.5, exit0 :
```
PID 439 PYTHON 3.13.5
PASS_LEGACY_PREFIX_REFUSES_VISIBLE_FIXED_UNIT
PASS_SNAPSHOT_NOMINAL_AND_REFUSALS 10
PASS_REAL_LOCAL_PREEXISTING_PYTHON_DETECTED 449
PASS_OWN_CHILD_REAPED
PASS_SCOPE_COOPERATIVE_FENCE_PREDICATES_AND_LOCAL_CENSUS_ONLY
```
Le premier test compile les trois lignes exactes des cinq lanceurs, avec doubles ps/systemctl : garde ancienne accepte liste vide, refuse une liste contenant l'unité fixe. Contre-exemple pré-fence explicitement conservé. Prédicat : nominal + 10 refus, dont mauvais MainPID/cgroup, InvocationID nul, unité étrangère, UID994 non vide, Python root étranger/UNKNOWN et staging non réconcilié. Census /proc exécuté réellement et détection d'un enfant Python root local PID449, enfant terminé et réappris. Aucune unité systemd créée ; les propriétés système et les listes de ce test sont synthétiques. Scratch local vérifié puis supprimé, PID449 absent : PASS_OWN_SCRATCH_REMOVED. Aucun coût ni opération restante.

## Suite utile / décision
M01/M02 : ne pas rejouer ce test local ; juger d'abord la suffisance du scope réel. Si une frontière contre tous les anciens canaux privilégiés est obligatoire, ce résultat ne suffit pas. Si une frontière commune aux lanceurs coopératifs recensés est admise sous cessation effective des anciens lots, préparer UN test natif sans modèle ni copie, en créneau coordonné : collision d'unités fixes, ancien préfixe réel après acquisition refusé, préparateur antérieur détecté, absence d'autres effets, extinction/cleanup, même unité et identité, et contrôle du contre-exemple de perte prématurée du fence. Tester la commande et les permissions exactes ; ne pas exécuter C2 avant décision sur cette preuve et qualification du delta de lancement. Aucun contournement de refus ou élévation de droit. Si une voie historique non coopérative est identifiée, ne pas annoncer exclusion globale. C2 reste BLOCK_M02_DOUBLE_START_EXCLUSION à ce reçu ; le sujet original reste gelé.

M03 R3c DEV GREEN 7679569017 est indépendant : ne pas concurrencer sa prochaine opération. M04/M05 poursuivent leur périmètre DEV. Aucun nouveau registre ni infrastructure, pas de fusion/activation, main/ETAT inchangés.
