# R07 addendum — réconciliation du correctif PR93 et retest de composition

**État combiné :** `PASS_SCOPE_R07_M04_GH_TRANSPORT_TO_M06_TRANSFER_DEV_ONLY` pour le témoin nominal source-extrait ; `PARK_ADOPTION` maintenu. Le verdict de sécurité `FAIL_SCOPE_M04_GH_EXECUTABLE_NESTED_SYMLINK_TOCTOU` concernait l'ancien blob candidat `201bf543f07f6ecaa1555d3f6cbc095ae30ecdda`, pas le blob candidat actuel.

## Réconciliation des preuves

1. Le challenge Transverse primaire #7739076475 est confirmé par le reçu `support/transverse-m04-gh-nested-symlink-review-20261215`, HEAD `fb6266062ba423eb42a04dde45862092dfd75ad3` : reçu blob `e82bb9ca4e06b1b249d195e900eb018a34a97c9f`, witness blob `0024408bb89e25a7972be6aa93657e53454986f6`, terminal blob `06794a1a8f340cf04e599c0742cecc3d3887d422`. Le commentaire #7739081122 se déclare explicitement doublon/corroboration ; il n'est pas compté comme une seconde revue indépendante.
2. M04 a ensuite modifié son propre candidat. Le blob courant de `jarvis/github_document.py` est `3d8b56e5c17d0645ddd318b51ab890efc4f7753d` : `_trusted_executable` retourne le chemin résolu et le constructeur stocke `str(trusted_exe)`, utilisé ensuite par `Popen`. PR93 est actuellement OPEN/DRAFT/non-merged, HEAD `3b31353f4a36c461ca56ddaf20bdd94688cc30c8`. Le test maintenu a été enrichi au blob `46cb37f79ace4693bef2277d8863cb9712bcbfad` avec `test_nested_foreign_symlink_swap_keeps_spawn_on_resolved_target`.
3. Le dernier compare observé de PR93 contre main `7ea4391b4970a1fa078ede3323545dc4ed4c8454` est divergent : 3 commits ahead / 2 behind. Le code source reste au blob `3d8b56e...`; le commit `3b31353...` ajoute le test de régression. Aucun rebase/merge n'est fait par R07.

## Retest R07 sur le blob candidat corrigé

Un nouveau processus isolé a exécuté `python3 -I -S -B witness.py`, Python 3.13.5, exit 0, stderr vide, scratch supprimé.

- Le chemin fourni est une chaîne de deux symlinks. Après validation/construction, le symlink intérieur est remplacé vers un exécutable marqueur différent.
- Le constructeur conserve le chemin final résolu ; le transport lance effectivement l'exécutable initial, pas le marqueur remplacé.
- Le même chemin fonctionne ensuite dans la composition source-extrait M04 reader/page contract → M06 `inspect_transferred_receipt`.
- Les refus précédemment testés restent : page mutée `DOCUMENT_COVERAGE_SEGMENT_HASH`, révocation finale `TRANSFER_AUTHORITY_NOT_CURRENT`, endpoint hors périmètre `GH_ENDPOINT_NOT_GRANTED`.
- 9 faux GET enfants dans le nominal ; 14 au total ; 4 vérifications de fraîcheur pour le scénario de révocation.

**Limite de ce retest :** le remplacement de symlink de ce témoin utilise le même UID dans le scratch. Il vérifie que le chemin passé au spawn reste épinglé, mais ne rejoue pas le scénario multi-UID de Transverse. Le contre-exemple multi-UID historique reste la preuve primaire pour l'ancien blob ; le test M04 enrichi est présent mais n'a pas été exécuté par R07.

Comme le témoin initial, ce retest est une composition **au niveau fonctions/extraits source-pinnés**, pas un import du package complet, un full-checkout, un registre Hermes natif ou un E2E produit. Le faux `gh`, les objets Git, le token littéral synthétique et le callback current/STOP sont des fixtures. Le loader upstream `_load("citations")` n'est pas exécuté ; le helper `quote_in_evidence` exact est repris comme extrait.

## Intégrité du retest

- Source M04 candidate : `jarvis/github_document.py` blob `3d8b56e5c17d0645ddd318b51ab890efc4f7753d`.
- Sources M06 et helper : blobs listés dans `source-pins.json` de `corrected-witness.tar.gz`.
- Witness : 30,248 bytes, SHA-256 `d69b7ecbfe1c9d29168ef2b87a553863d3a0bcaee4434c56deaaacaf01de6537`.
- Terminal : 755 bytes, SHA-256 `b66003beefd659c1a139f64243e92375e1768b7ebc3d50a2660a65c1d9b9bf6a`.
- Archive : 10,957 bytes, SHA-256 `45cb8766b3d6b526f985695dafd376773231d50d4f1d5d045c8caa7c83dec50d`. Elle contient le witness, terminal, source pins et `attempts.log`.

Deux RED de construction du témoin sont conservés dans `attempts.log` : shebang généré avec un échappement incorrect, puis chaîne de journal du faux enfant mal échappée. Ils ont échoué avant un test produit exploitable ; correction du témoin uniquement, puis exécution fraîche réussie. Aucun code candidat M04/M06 n'a été modifié par R07.

## Décision et prochain geste

Le retest confirme le raccord fonctionnel borné avec le nouveau blob M04, et la correction de chemin résolu est présente. Cela ne vaut ni revue formelle indépendante, ni qualification complète de PR93, ni preuve de credential/token scope, identité runtime, transport réel, T03 ou T04. PR93 reste DRAFT ; full-checkout, revue distincte et refresh du candidat contre le main courant restent dus au propriétaire M04. M06 n'adopte rien sur ce seul reçu.

R07 ne modifie pas le candidat, ne rebascule pas son support branch sur main et ne touche pas à `ETAT.md`. Le lot M02→M01 précédent reste inchangé ; l'activité physique de l'ancien chat R07 demeure UNKNOWN. Aucun STOP levé, demande bloquée/masquée rejouée, permission ou coût ajouté, Oracle/modèle/projet réel/service/activation utilisé.
