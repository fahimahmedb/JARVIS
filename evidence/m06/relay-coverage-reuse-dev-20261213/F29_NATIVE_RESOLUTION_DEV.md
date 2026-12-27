# M06 — F29 DEV : version de skill réellement sélectionnée
2026-12-13. Suite du lot F29_NATIVE_LEDGER_INTEGRITY_DEV.md au parent 3b1d3c9410fe145677d2dc60bed30ac2db0cd7e3. Main f58ab30710f217b11912e5251eb3dccac63ac885. I7.d/I7.f : rollback exact et version effective, pas simple booléen ni nouveau registre.

## Test exécuté
Mac Python3.13.7 PID30261 scratch neuf, PID30353 python3 -I -B resolution_probe.py, exit0. Trois sources Hermes complètes récupérées au pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64 et rehashées avant extraction AST : agent/skill_utils.py 8b8ef9fe2513bf5a45c59bfcf71c5b0e1f02d71f, tools/skills_tool.py 1c065f7faa73f27da69441fa7042ad67104f571f, tools/skills_tool_plugin.py 90393497adc11f4462f458858380436c8ae42f68. Corps natifs exacts locate_skill, _collect_skill_candidates, pick_skill_candidate, get_skill_search_roots, iter_skill_index_files et dépendances de chemin/parser/ambiguïté. Répertoire local/projet synthétiques, roots via getters fixture ; callback quarantine explicitement simulé benign, fallback parser simple de fixture (aucune prétention de sécurité du scanner), catalogue not-found adapter non sollicité. Pas full skill_view, preprocess, modèle, autorité, concurrency ou runtime permanent.

Oracle indépendant de fixture : chemin canonique attendu et manifest complet des blobs Git des deux fichiers SKILL.md et references/guide.md, relecture après résolution, refus d'un lien ou fichier supplémentaire. Le manifeste ne vient jamais du résolveur. Comparaison réelle des octets, pas une preuve d'isolation OS ni gate intégré.
- Nominal : package sélectionné exact, accepté.
- Project root de priorité native supérieure : contenu différent sélectionné par comportement prévu, oracle refuse.
- Même root, SKILL.md byte-identique, package peu profond vs baseline profonde : native résout vers le peu profond, support différent, oracle refuse malgré hash SKILL.md identique.
- Même tier avec SKILL.md différents : native refuse ambiguïté.
- Support du package attendu changé de même taille : oracle refuse.
- Support supplémentaire : oracle refuse.
- Après rétablissement exact, oracle accepte. 7 observations conformes, aucun replay du test ledger précédent. PASS_SCOPE_M06_F29_NATIVE_RESOLUTION_AND_PACKAGE_PIN_DEV_ONLY.

## Décision de convergence F29
REUSE resolver/ledger natifs avec pin indépendant du package autorisé par Git, chemin sélectionné réel, tous les fichiers de support, version et admission au point d'usage. La restauration du ledger ou le hash de SKILL.md seul ne suffisent pas à déclarer le rollback. Réutiliser contrôles d'identité M04/M06 existants ; ne pas créer un deuxième catalogue. Préférer staging privé quiescent et relecture complète avant admission ; ne jamais changer un skill actif sur cette seule preuve. Pour une intégration runtime, contrôler version effectivement livrée au modèle, preprocessing et caches/sessions fraîchement réinitialisés ; scanner et autorité réels restent distincts. Aucune modification du résolveur natif, pas de prétention de faille générale. Aucun gain intellectuel établi, aucune promotion. F29 test de skill réel nécessite modèle M02 admis et corpus distinct : dev/validation/final, final gardé par évaluateur distinct.

## Preuves
resolution_probe.py blob 233df50253427360f7fbc1416d79dfca84f3f659 ; resolution_probe.log blob 79367e9c16f536ffdcc9dc96f48ff2a31accc9b0, 723 B, SHA256 bdeb4d9c56a3a79ada196aa6cc594b252fcd1f7a5b74b3c9f112b14361e2e6b5. Hachage/transport base64 PID30373, blob distant identique au calcul. Reproduction : sources complètes aux 3 pins, script à côté, python3 -I -B resolution_probe.py, scratch neuf ; licence MIT Hermes au blob déjà conservé 6dd14de3f2831fa3022aaa0ac8012d103cf18fd4. Fixture interne supprimée et PID30389 PASS_M06_OWN_SCRATCH_CLEANUP True. Aucun changement de main/ETAT, Oracle, AMD, runtime actif, droit, secret, dépense ou installation. Mac facultatif DEV, non dépendance produit.
