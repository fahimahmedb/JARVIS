# M02 — raccord DEV de l'échange HTTPX et du second tour B/E

## Décision de périmètre

REUSE exact du parseur `8564f7df04477ea42a623f1316e2ffe04da4de4f`, du test chargeur Astra `ce91ea3d694a8962cf709fef61378a8f706da54d` et du contrat feedback_turn. Base PR23 `cc69c6e30120164b3c748e782598e889453f2879`. Aucun changement du pilote C2, d'Astra suspendu, du moteur, du modèle, de l'état de tentative natif ou de l'autorité. Ne pas relancer une action bloquée/refusée. Le manque explicite de la livraison ASTRA-RECEIPT.md `c1c3af0875392e1e3e090c19a04d31e35cf70525` est le raccord de l'identité de la tentative et du corps réellement transmis à la réponse reçue, avant consommation atomique externe.

## Livraison

- `m02_feedback_exchange.py` blob `1835740aaa19a6f4f6452e155aa8301b5d6da972`, SHA256 `331efa42a609d142946cb1cf5c472be3dfd9086d2b52d3f9b806d0730257b9a4`.
- `test_m02_feedback_exchange.py` blob `011ef3a353251fa297a7c57dce85eaf5c0c5ad68`, SHA256 `cdef345120020cc94d0e02a08fa292b30094c1daf541e67a54433d16bc343533`.
- Journal `exchange-final.log` blob `fb5d404d749ce4f8fc5b36149f3193f692ed2a45`.

Au point de transport EXISTANT et effectivement admis, capture_request reçoit la vraie requête tamponnée avant envoi et l'identité observée du contexte natif. Elle n'envoie rien et n'autorise rien. bind_feedback_exchange vérifie l'objet request attaché à la réponse, l'absence de redirection, méthode/destination/corps inchangés, identité mission/run/attempt/arm/scope/turn, pins indépendants du prompt, de l'enveloppe HTTP et du contenu de réponse, absence d'outils/streaming, statut et parseur existant. Ne traite que réponse déjà tamponnée et fermée, sans read/iter/send. Retour interne BOUND, delivered et exact texte UTF-8 ; seule la projection message de feedback_turn est destinée au modèle. Ne jamais journaliser ces objets ou les headers.

check_revision_request réutilise le principe de comparaison de continuation M01 (`37c146af8aa0d811e33010e9d373363abba3054b`) pour le profil B/E sans outils : même identité sauf tour 0→1, préfixe des messages inchangé, ajout unique de la réponse observée à l'octet près et du rendu exact du feedback binaire/diagnostique consommé, budgets de sortie déclarés indépendamment, autres réglages inchangés. Adapter seulement si le vrai rendu natif correspond au contrat, sinon UNKNOWN et réexaminer. Le fixture renderer est explicite et ne prétend pas être le rendu Hermes.

Les pins attendus et les reçus observés doivent provenir du contrôleur/transport admis, pas être fabriqués depuis les valeurs à vérifier. L'identité d'objet HTTPX et les digests ne sont pas une preuve d'authenticité réseau, de session fraîche ou de dispatch. Les bytes sont l'entité HTTP décodée, pas le flux TCP/TLS ni une transcription JSON. La capture conserve brièvement une référence controller-only à la requête ; pas de persistance ni copie/log des headers. Une capture/réponse toutes deux substituées avec identité/pins égaux est indiscernable sans état natif de tentative : le caller doit conserver le vrai lien d'échange et consommer atomiquement la révision unique, avec contrôle d'autorité/STOP et budgets totaux. Pas de nouveau registre. Un résultat positif reste execution_authorized=False.

## Preuves réellement exécutées

Conteneur local Python 3.13.5, HTTPX 0.28.1, MockTransport uniquement, aucun réseau/modèle/hôte/secret. Parseur et chargeur Git exacts vérifiés localement. Les cinq sources Astra rehashées selon les pins du chargeur existant : feedback/projection Git complets, strategy L8-18/L43-132 et reasoning L12-125 SHA256 et longueurs exacts. Aucun replay de la suite historique 7/7. Première suite nouvelle 12/12, puis finale 13/13, ne pas sommer. PID3803 2026-12-14T12:24:40Z, exit0, terminal exact. Contre-exemple observé : deux réponses identiques issues de deux requêtes distinctes ; ancienne composition avec association fournie à tort par caller consomme REVISE, nouveau raccord refuse EXCHANGE_DRIFT avant consume. Ce n'est pas une faille d'Astra si son prérequis d'association authentifiée est respecté. Cas croisés de tentative/pin/destination/méthode/corps, même texte autre enveloppe, HTTP erreur et provider error, profil outil/streaming, redirection, réponse non lue, STOP/UNKNOWN/dispatch et révision altérée refusés. Parcours B binaire et E diagnostic et réparation ACCEPT sur oracle fixture indépendant par inspection ; consume est une liste locale, **pas** preuve de claim atomique natif. Aucune mesure de qualité modèle ou d'amélioration de l'intelligence réelle.

Reproduction depuis clone de confiance ayant déjà les objets Git épinglés : `python -B evidence/oracle/reuse/m02-dedicated-model-20261213/native-response-adapter/test_m02_feedback_exchange.py`. En conteneur détaché, `--pins-dir` exact selon chargeur historique ; aucun fetch. Le transport des tests est MockTransport, pas une voie de lancement.

## Handoff

M02 seul reprend ce delta au raccord du véritable évaluateur admis, en utilisant le point de transport existant et l'atomicité déjà prévue ; M06 peut consommer les principes de contrôle apparié sans confondre B/E et ablation F29. C2 gelée, R4 hôte bloqué, T04/T03/M02 réels NON_EXECUTED par ce lot. Aucun merge, main/ETAT, mutation hôte, nouveau droit, admission ou coût engagé.
