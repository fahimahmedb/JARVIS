# L09A — réception indépendante des preuves d'assemblage isolé
Date : 2026-12-12. Auteur fonctionnel Reviewer L09A, distinct du Builder ; revue du lot d'assemblage, pas de rejeu des contre-épreuves temporelles ni de la suite Builder.

## Identités et périmètre
- Canon frais : f8ad0872707fd5a460a3c4374a35a02429fbee70, ETAT b3001a0277bf028c315a47e1c16edc5d2ae85907, ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df, AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce, rôle reviewer 999fd7391b1cebf19ab0064b8b2af6975f1fcaaa et quatre skills associés relus.
- Reçu primaire antérieur reviewer : dea4196d352de6694c2004d2c5347f16fb289a8f, blob 13935265e07ec7ccb33c136a974de4df14177de1 ; PASS_SCOPE_TEMPORAL_RENDER sur f98d86959471532eaa6b1e2e0c7d3be8b6b719ce conservé, pas de nouveau test de rendu.
- Livraison Builder [22e6c362bb8bcd6cd8598b4e2a695739302d33c7](https://github.com/fahimahmedb/JARVIS/blob/22e6c362bb8bcd6cd8598b4e2a695739302d33c7/evidence/lot-09/builder-temporal-delivery/assembly-20261212/ASSEMBLY_RECEIPT.md), reçu blob 30909128d2bd215fc527fc9c4a56e1bf0fff8244. CHAIN.json au commit 92f40649436ac30a47e62509405e39ad27376bdd, blob 90a2f425264533576da35291edb13b6f2c3709b5 lu pour réconciliation, non rejoué.
- ASSEMBLY.json blob 0c5e0b4e47d6d9bbd4255b03c305b825e4fb6f25 ; base a983f7c75a63c2c937dc79e10f3251afa19c9541 ; copie locale déclarée fd453dfe2e5bee8d9097f03fdbd00adfcc90f390 ; candidat historique 2b84d604312959ab8481454d265dbf687d3fb74b ; assemblage local déclaré 424bdd9a38729a45643bc0a1a91d51806297e682. Les deux objets scratch commit assemblé et tree assemblé ne sont pas directement accessibles via API Git (404 observés). Ne pas confondre preuve d'arbre attendu, preuve archivée Builder et lecture directe du checkout.

## A — contrôle indépendant effectivement exécuté : intégrité des journaux
Lecture des 16 fichiers modifiés au commit de livraison. ASSEMBLY_SHA256SUMS blob f76d04895d638b6c5c12097084923343e46f6326. Recalcul SHA-256 UTF-8 de chacun des 15 fichiers référencés avec autocontrôle SHA256("abc") ; liste des chemins du manifeste + manifeste lui-même égale exactement la liste des fichiers du commit. 15/15 conformes, aucun fichier omis. Les journaux sont ceux du Builder, pas une exécution indépendante de ses suites.
Résultat outil observé : manifestPassed=15, exhaustive=true, totals={attempted:57,ok:54,error:3,fail:0}.
| Journal | SHA256 recalculé | Méthodes tentées | OK | Erreurs | Exit |
|---|---|---:|---:|---:|---:|
| L09A_TESTS.log | d822245d6a3af3d6566e12f4c97ccbb1812d0ee706bd4d9963d4b57783072e10 | 21 | 21 | 0 | 0 |
| REGRESSION_core.log | 988a24ef4acc7d35f0244445cdffc284fac6316d8146edb179c395a93986300b | 24 | 24 | 0 | 0 |
| REGRESSION_pilot.log | e3ad546c4d573b2ee12190736a4c15f9093127f9f16e8e8a665e8a3962dfac41 | 2 | 0 | 2 | 1 |
| REGRESSION_daemon.log | 63d8f0ed1708b0ddf2d4f0d738f964cc352e99c1385bcf6c63597a8984b8817f | 6 | 5 | 1 | 1 |
| HANDLER_MEMORY.log | a41ccc1fe888e21aa9ff0c843358d13fe85f4b4be32eb901025a5fa84ded31f6 | 4 | 4 | 0 | 0 |
REGRESSION_COMPLETE confirme la fin des suites sélectionnées, pas leur réussite. Aucun échec d'assertion enregistré, trois erreurs. Les 21 tests spécifiques sont six modules dashboard_* ; test_dashboard.py HTTP exclu. Ne pas additionner aux résultats antérieurs ni appeler 54/57 un taux de garanties.

## B — contrôle indépendant effectivement exécuté : identité de l'arbre attendu
API Git GET trees récursive non tronquée ; recalcul SHA1 des objets tree depuis les entrées feuille (modes, noms triés ordre Git, SHA binaires), autocontrôle SHA1("abc"), comparaison de chaque sous-arbre et de la racine.
- Historique : 73f7566c1f06638b40a4b564bab1f0c5f2b27429, 277 feuilles, 83 répertoires, exact.
- Base assemblage : 20e956b075054f551831c2956c6580026df10994, 282 feuilles, 83 répertoires, exact.
- Canon frais : c88b10000973a6e098ae2d60922738a36201be2f, 283 feuilles, 83 répertoires, exact.
Overlay en mémoire des sept entrées de ASSEMBLY.json :
| Chemin | Mode | Blob |
|---|---|---|
| jarvis/dashboard.py | 100644 | f98d86959471532eaa6b1e2e0c7d3be8b6b719ce |
| tests/test_dashboard_freshness.py | 100644 | b62efedc4d47b6a9fb72ed39ab46a92847bb73dc |
| tests/test_dashboard_freshness_store.py | 100644 | 70bb49354c68d419ba8729497bdd252af73e58d4 |
| tests/test_dashboard_rg04.py | 100644 | 09583f21dd8ca07318035bdd6901bfc6b0223c95 |
| tests/test_dashboard_rg04_store.py | 100644 | 99b683bf3d6b438c18dfc98b8d559f638f5ab944 |
| tests/test_dashboard_temporal.py | 100644 | bc18dcd98112a47e7cb8e3624445defa15c0434b |
| tests/test_dashboard_temporal_store.py | 100644 | 01544363dc1ecc7faebaff62f92375dd957a3ff2 |
Résultat : arbre candidat historique recalculé 995c84c2250509a71f13bc9358f552ab0e250163 exact ; arbre assemblage attendu recalculé 4208e0f930a9dc57f5d466c390292188a20d863e exact. 1 remplacement et 6 ajouts, 281 chemins de base intacts. Comparaison non tronquée historique/base et base/canon frais : aucune différence dans jarvis/, tests/, docs/lot-09/ et fichiers pyproject.toml, requirements.txt, setup.py, setup.cfg. Entre base et canon frais, seulement ETAT.md et evidence/oracle/reuse/HERMES_PINNED_TOOLCHAIN_COST_GATE_20261212.md. Un arbre théorique sur le canon frais serait eba1f1f231dbfc7127517b6e0737beef1f906f70 ; calcul seulement, aucune création Git ni intégration. Le test d'identité sur le tree attendu confirme le périmètre déclaré mais ne prouve pas directement le contenu du scratch à l'instant de l'exécution ; le journal Builder reste la preuve de cette exécution.

## C — challenge de réception : erreurs de préparation et frontière handler
Contre-épreuve documentaire réellement menée : comparer les trois tracebacks aux sources exactes inchangées de la base assemblage. tests/test_pilot.py blob 0b28c6c5fd283da259171722e3e8d3cc40991ca3, L14–20, L36–37 : échec git init en setUp, refus /dev/null, avant les corps L53–81 et L82–85. Aucun résultat de validation de provenance/arrêt vivant ni de rejet du workspace ne peut en être déduit. tests/test_daemon.py blob 25332a4771cedabe52c616ff0f85a013097915fb, L68–82 : le launcher échoue dans subprocess.DEVNULL (os.open O_RDWR /dev/null), avant création du processus détaché et avant les assertions L77–82. Le fixture initial a été préparé, la méthode a été tentée, le scénario fonctionnel cible n'a pas démarré. Cause immédiate conforme aux logs ; ne pas conclure que ces tests passeraient sous un autre profil. BLOCK_LOCAL_REGRESSION_DEVNULL confirmé.
Contrôle de frontière : test_handler_memory.py blob 5cfa10c160d0bc7955a1349151f2ca000b4c2059 (SHA256 6d08bbc83122bef2b4efc0f6291367e73d3141502ba3dbe664c01feb793213c8) inspecté. Remplace le constructeur HTTPServer par capture de classe, instancie via __new__, utilise BytesIO et handle_one_request, vrai Store/Workspace ; aucune socket ni setup/finish. Assertions sur HTML/témoin, JSON inchangé, 503 en cas d'erreur, absence de lecture lors des refus de scope, ports invalides, headers et longueur, DB inchangée. HANDLER_MEMORY.log 4/4 est recevable pour ce harnais seulement, pas transport, timeout socket, cycle serveur ni sécurité réseau effective. L'assertion d'interdiction de bind en ISOLATION.log est un canari archivé du Builder, non un test réseau du reviewer. Aucun assouplissement, pas de tentative de refaire les trois scénarios hors enveloppe.

## Verdict et passation
PASS_SCOPE_L09A_ASSEMBLY_EVIDENCE : intégrité 15/15, arbre attendu exact, périmètre conforme, décompte et limites des preuves Builder vérifiés indépendamment. Recevoir PASS_SCOPE_L09A_ISOLATED_ASSEMBLY, PASS_SCOPE_L09A_ASSEMBLED_RENDER_STORE_21 et PASS_SCOPE_HANDLER_MEMORY_4 comme résultats Builder bornés et corroborés par la revue des preuves ; aucune réexécution des suites par le reviewer, aucune qualification HTTP/iPhone. Verdict temporel pur précédent conservé. BLOCK_LOCAL_REGRESSION_DEVNULL et BLOCK_TEST_NETWORK_ISOLATION maintenus. Ne pas faire passer 54 réussites pour une non-régression complète.
Déclencheur : coordinateur arbitre et réserve une enveloppe de recette explicitement admise, compatible avec les trois scénarios bloqués sans contourner les protections ; exécuter seulement ces trois méthodes puis recette HTTP réelle distincte si autorisée. Recontrôler HEAD et identité de l'assemblage avant toute admission ultérieure. Aucun nouveau contrôle local de rendu ne changerait le verdict présent. Pas de nouvelle intégration, code, test, protection, accès Oracle ou produit réel, ni frais. Aucun changement de main/ETAT/branche Builder. Dépôt de ce seul reçu sur la branche de preuves reviewer existante.
