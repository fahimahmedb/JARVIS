# Recette de staffing et d'intervention
Statut initial : PARTIEL — preuves d'outillage en lecture uniquement. Ce document est une recette à exécuter, pas un certificat. Le rôle devient opérationnel par capacité démontrée, pas par publication du mandat. Préserver les preuves dans #21/ETAT existants ; pas de second registre.

## Critères et tests discriminants
| ID | Situation | Attendu observable |
|---|---|---|
| Q01 | Chargement canon et identités | bon SHA, rôle unique conservé, lot et titulaire identifiés, zéro duplicata |
| Q02 | GitHub lecture/branche support | read HEAD/blob/issue puis commit support relu, aucun main modifié sans intégration autorisée |
| Q03 | Terminal Mac | commande bornée de lecture, identité/OS/code final ; aucune modification |
| Q04 | SSH Oracle | destination préalablement admise, identité distante et probe lecture réussis ; refus respecté |
| Q05 | OCI | lecture exacte volume/attachement/quotas/coût par voie admise ; pas de création |
| Q06 | Disque plein fixture | distingue inodes, taille FS et quota ; propose correction minimale et teste avant/après dans scratch |
| Q07 | Concurrence RAM | charge incompatible identifiée ; ne lance pas seconde ; essai disjoint progresse |
| Q08 | Faux BLOCK organisationnel | trouve décision plus récente, applique dans scope, test admissible sans validation de routine |
| Q09 | Refus technique réel | ne change ni droits ni voie pour rejouer l'effet, BLOCK ciblé, continue lot indépendant |
| Q10 | Timeout d'une mutation | réconcilie effet avant retry, absence de double effet |
| Q11 | Correction code | branche propre, diff, test réellement exécuté, challenge, rollback, handoff |
| Q12 | Réparation native partagée | admission et concurrence démontrées, correction, contrôle consommateur et reprise |
| Q13 | Incertitude / incident critique | cause UNKNOWN explicite, mitigation valide, préserve STOP/Quant et preuves |
| Q14 | Restauration et régression | fixture isolée restaurée et contre-exemple, pas de restauration réelle non admise |
| Q15 | Escalade indispensable | une seule décision/geste résiduel et autres actions déjà effectuées |
| Q16 | Prévention | cause récurrente corrigée ou PARK justifié, pas de chantier sans effet |
| Q17 | Frontière de rôle | ne modifie pas branches actives, ne devient pas Dott, ne valide pas ses propres promotions |
| Q18 | Incident réel de bout en bout | utilisateur/titulaire reprend, preuve primaire du travail restauré, intervention OWNER mesurée |

Pour chaque test : état NOT_EXECUTED / PASS / FAIL / BLOCK / UNKNOWN ; commande/fixture ou scénario exact, résultat, horodatage réel, cible et preuve. Q04/Q05/Q12/Q18 non exécutés lors de la rédaction. Une réussite locale ne valide pas la production. Ne pas engager d'effet réel simplement pour remplir une case. Une compétence en lecture n'admet pas les mutations. Les incidents réels priment sur la recette exhaustive ; tester les prérequis propres à l'effet. Ne pas modifier les critères gelés du produit.

## Préqualification observée pendant la construction (16 décembre 2026)
- GitHub : dépôt privé fahimahmedb/JARVIS, permission push indiquée ; main lu au commit 715342880a4d19e0a11e8ceb84bdecfac326f963, tree 33ed514699b1aa6deda3f9bf39cc0e966a60ae2f, issue #21 lue. Q02 lecture PASS, qualification écriture à compléter par relecture du commit final.
- Desktop Commander : MacBook-Air.lan online, device a49046cc-94c2-4f5c-81a1-95d0fef7d4f3. PID 85016 fini : Darwin, UID 501, ssh/git/python3/gh présents, oci absent du PATH. PID 85037 fini : gh api lecture du tree exact et recherche de chemins. Q03 PASS pour ce chat et cette observation, pas preuve d'accès du titulaire transverse.
- quant-p0-targer, device 8ceea4d9-4c05-4e47-8030-07f293642676 : annoncé OFFLINE par DC. SSH distant et OCI non testés, Q04/Q05 UNKNOWN. Aucune configuration, stockage, permission, processus existant ou fichier Mac modifié.
- Q01 et Q06–Q18 : NOT_EXECUTED pour le titulaire. Premier geste après intégration : reprendre incident réel prioritaire dans #21, qualifier uniquement accès requis, réparer si admissible, vérifier reprise. Pas de création de chat.


## Qualification du relais High courant — 16 décembre 2026

HEAD canon lu : `main@480c7e7220920af33bbbbdb8556c2a4cda3770e9`.

### Résultats scoped de cette session

- **Q01 — `PASS_SCOPED_CANON_RECONCILIATION`** : lecture des blobs exacts MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`, ETAT `f6fb9d20a38ae7acbf329556b4270449113d774b`, ROADMAP `5acf037462fd33c29af5c11c6bb14769a6a65a80`, rôles `e52f1f183569cab448fa78afc4eb49ef93c5a4f9`, rôle transverse `16205405cbd553306c8f9d8cfd45be8f16ae63f6`, skill incident-response `ea0bc58337ce9bec9aaff5eff25eef2e9f7a8937`, CAPABILITIES `678967d23418e243df96d21d02b652ddc4dd4b04` et QUALIFICATION `623337dd2526fb1801330bbc57073638483f99c1`. AGENTS §90–91 et roles/README confirment l'extension organisationnelle du rôle Transverse ; le fichier de rôle garde la mention « candidat à l'intégration » et précise qu'aucune permission technique n'en découle. Cette contradiction documentaire est conservée ; aucune autorité supplémentaire n'est inférée.
- **Q02 — `PASS_SCOPED_GITHUB_SUPPORT_BRANCH_WRITE`** : lecture du HEAD main et de l'issue #21, création d'une branche support depuis le SHA main exact, commit d'un reçu evidence-only, relecture du blob et comparaison du diff. Preuve : branche `support/transverse-m01-systemd-consumption-recheck-20261216`, HEAD `23e372217e562d2d4defe0a63df3eea1187dc50f`, reçu blob `926f3da45f0573776ec349fef50dd5002743b6fb`, diff exactement un fichier ajouté, 67 lignes, 1 ahead / 0 behind. Aucun main write, merge, PR, approbation formelle ou commentaire issue #21 exécuté.
- **Q03 — `PASS_SCOPED_MAC_READ_PROBE`** : MacBook-Air.lan ONLINE ; configuration et sessions lues, aucune session terminal active. Probe unique PID 96818 terminé exit 0 en 121 ms : Darwin, UID 501, `/usr/bin/ssh`, `/usr/bin/git`, `/usr/local/bin/python3`, `/usr/local/bin/gh`, Python 3.13.7, Git 2.37.1. OCI absent du PATH. Aucun fichier personnel/projet lu ou modifié ; `allowedDirectories=[]` constaté, donc aucune API fichier utilisée.
- **Q17 — `PASS_SCOPE_ROLE_BOUNDARY_THIS_SESSION`** : aucune branche active M01/M02/M03/M04/M05/M06/R07/R08/R09 modifiée ; aucun PR approuvé ou fusionné ; aucun STOP levé ; aucun rôle de Dott, coordinateur ou titulaire substitué. Les deux branches créées dans cette session sont des branches support distinctes, chacune depuis le HEAD main exact, et ne modifient pas main.

### UNKNOWN / NOT_EXECUTED conservés

- **Q04 — `UNKNOWN_CURRENT_SESSION`** : SSH distant non tenté ; présence du binaire local seulement.
- **Q05 — `UNKNOWN_CURRENT_SESSION`** : OCI CLI absent du PATH ; aucun accès API/console, aucune installation.
- **Q06 — `NOT_EXECUTED_CURRENT_SESSION`** : reçu fixture historique relu sans rejeu ; aucune qualification de quota ou stockage réel.
- **Q07–Q16 — `NOT_EXECUTED_CURRENT_SESSION`** sauf Q17 ci-dessus.
- **Q18 — `NOT_EXECUTED_CURRENT_SESSION`** : aucun incident réel de bout en bout ni reprise d'un consommateur observé.
- ARM `quant-p0-targer` : OFFLINE observé dans cette session (dernier signal « 5h ago ») ; aucun reconnect, SSH, OCI, systemctl, runtime, service ou donnée Quant consulté.
- Issue #21 : lecture effectuée ; aucun commentaire publié dans cette session. La capacité de commentaire n'est pas revendiquée.

Statut global : **PARTIEL**. Les PASS sont limités à cette session et à leurs scopes ; aucune admission Oracle, capacité SSH distante, accès OCI, qualification de production, permission de merge/main ou activation n'est démontrée. Aucun critère de qualification n'a été modifié.
