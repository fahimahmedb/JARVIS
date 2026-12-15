# M03 T6 — réserve de vérification et choix de mode (DEV fixture only)

**Verdict :** `PASS_SCOPE_M03_T6_BUDGET_POLICY_FIXTURE_ONLY` / `PARK_PRODUCT_T6_NOT_IMPLEMENTED`.

## Identité et sources épinglées

- Main de base du témoin : `43bd0a61c79fcecc7ece6e0b664c4a76671dda2f`.
- `MANDAT.md` : blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md` : blob `60aacdfab4617ce65fbb07360c2ab221e604d411`.
- `ETAT.md` au moment de création : blob `ee8fdd6e8b9ca2b1ab70b03e5b13cb6132ee0f14`.
- `ROADMAP.md` : blob `5acf037462fd33c29af5c11c6bb14769a6a65a80`.
- M03 SFD : blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- M03 stratégie : blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- `jarvis/core.py` : blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.

Le test est le T6 stratégique M03, distinct des tests produit L12 T01–T16. La stratégie fixe un budget restant de 3 unités, une réserve de vérification de 1, donc 2 unités dépensables pour le travail ; multi-rôles à 4, direct à 2. Mode direct seulement s'il est qualifié ; sinon PARK, et variante directe non qualifiée => BLOCK.

## Test exécuté

- Témoin : `witness.py`, Git blob `0de9e0bca06387b3e41cdc98167bd65bd3d54249`.
- Terminal : `terminal.log`, Git blob `4eae37ed43787cecf9e3b296aec18ac089db2b2a`.
- Commande réellement exécutée : `python3 -I -S -B /tmp/witness.py`, sur une copie scratch des octets exacts du blob distant.
- Recalcul local de l'identité Git du témoin : `0de9e0bca06387b3e41cdc98167bd65bd3d54249`, identique au blob distant.
- Environnement : CPython 3.13.5, bibliothèque standard, aucun réseau ni service externe.
- Résultat : 10/10 tests, `OK`, code retour 0.

Cas couverts : scénario 3/1/4/2 ; impossibilité de consommer la réserve avec le mode multi-rôles ; BLOCK si le direct n'est pas qualifié même si un autre mode serait moins coûteux ; PARK si le direct dépasse le budget dépensable ; coût de planification inclus ; coûts inconnus et booléens refusés ; réserve supérieure au budget refusée ; réserve de vérification consommée une seule fois après le travail ; vérification au-delà de la réserve refusée.

## Limites et challenge

Ce résultat vérifie uniquement un témoin de politique synthétique écrit pour T6. Il ne teste ni le package JARVIS, ni Astra, ni un budget runtime, ni un comparateur D/F/A, ni une ressource Oracle.

Dans `jarvis/core.py`, la seule surface de quota observée est `Store.simulate_quota`, explicitement test-only. Elle ne constitue pas un budget de mission, ne réserve pas de coût de vérification et ne prouve pas une intégration stratégique. Aucun comportement produit n'est donc déclaré PASS.

Contre-exemples traités : un plan multi-rôles qui tenterait d'emprunter la réserve ; un mode direct non qualifié alors qu'un autre mode semble moins coûteux ; un coût de planification omis ; une réserve insuffisante ; une seconde consommation de vérification. La politique refuse ou PARK au lieu de basculer silencieusement.

## Recontrôle après exécution

- Main observé ensuite : `040c5dbd739495256135da7ff303aaea031a9096`.
- `ETAT.md` courant au recontrôle : blob `92ee36956e3441767a353241dfffd4ec249f0c73`; T6 n'y figurait pas encore avant la présente consolidation.
- Blobs M03 SFD, stratégie, `jarvis/core.py`, MANDAT, AGENTS et ROADMAP inchangés par rapport aux pins ci-dessus.
- La branche evidence-only est restée distincte : comparaison avec main au recontrôle, diff limité à trois fichiers ajoutés (`RECEIPT.md`, `witness.py`, `terminal.log`), aucun changement de source. Aucun rebase ni merge.
- Au contrôle, aucune branche, commit, PR ou revendication T6 antérieure visible ; activité physique des autres fils toujours UNKNOWN.

## Décision

- `PASS_SCOPE_M03_T6_BUDGET_POLICY_FIXTURE_ONLY`.
- `PARK_PRODUCT_T6_NOT_IMPLEMENTED` : aucun consommateur de budget de mission/réserve de vérification n'est actuellement prouvé dans le pilote JARVIS.
- Réutiliser ce fixture au raccord d'un mécanisme stratégique existant effectivement admis ; geler auparavant fixtures, oracle, quotas et mesures avec BA/QA selon la stratégie. Ne créer ni seconde file ni nouveau ledger.
- Ne pas modifier `core.py`, `model.py` ou `supervisor.py` pendant que PR99 reste OPEN/DRAFT et touche ces surfaces ; aucune intégration ou promotion n'est demandée.

Aucun code produit ni test produit n'a été modifié. Cette branche evidence-only ne touche pas ETAT, PR20, PR99, main, runtime, Oracle, Quant, projet réel, permission, quota réel, STOP ou activation.

**Prochaine action :** PARK le produit T6 jusqu'à l'identification du consommateur budgétaire existant et de son admission ; conserver le fixture pour la recette ciblée, sans relancer les lots déjà terminés.
