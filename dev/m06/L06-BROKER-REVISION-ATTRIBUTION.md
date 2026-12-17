# L06 · le même contenu ne suffit pas à attribuer un appel d’outil à une autre révision

**Vérifié en DEV, deux appels directs authentiques au broker, quatre liaisons contrôlées (code 0).** Candidat [M04 `07c8d6b2a2c2a947f14eac0a241db97b1b2a1e64`](https://github.com/fahimahmedb/JARVIS/blob/07c8d6b2a2c2a947f14eac0a241db97b1b2a1e64/dev/m04/L06-OBSERVED-TOOL-CALL.md), qui distingue le banc, les archives et l'usage réel. Ce contrôle indépendant vérifie une autre ambiguïté : même outil, projet et chemin, contenu et blob Git identiques, **révisions différentes**.

1. Appeler `git.source` sur la première révision dans le banc natif `ToolTests`. Le résultat est attribué à cette requête.
2. Avancer le dépôt fictif par un commit vide, sans changer l’octet lu. Vérifier les deux révisions différentes et le même blob de source.
3. Demander l’état du test pour la seconde révision en donnant la première observation : aucun crédit. Exécuter alors l’appel exact à la seconde révision : crédit dans ce seul périmètre. Vérifier aussi le refus de réutiliser cette seconde observation pour la première révision. Deux appels seulement ont eu lieu.
4. Le broker n’a pas écrit dans SQLite. Le dépôt fictif reste propre. Dans les quatre cas, disponibilité actuelle non vérifiée et usage en vraie demande non établi. Aucun réseau, aucune action, aucun modèle.

**Résultat discriminant :** `EXECUTION_OBSERVEE` / `NON_ETABLI` / `EXECUTION_OBSERVEE` / `NON_ETABLI` (exacte A, croisée A→B, exacte B, croisée B→A). M06 a repris les blobs du broker référencés par M04 sur `eec852a9579c343bd26b391ebfaa1d9864e9fd73`, plus `observed_tool_use_fixture.py` ci-dessus, sous Python 3.13.5 dans un dossier jetable. Ni la suite de cinq outils ni la question signée n’ont été rejouées.

- `jarvis/tools.py` / `a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7`
- `jarvis/pilot.py` / `9f36c0d420620c9ff4ff3a883047d98063b44ff0`
- `jarvis/memory.py` / `74fe8113f3512d58450d3342d33ed8cdaebd8d56`
- `tests/test_tools.py` / `19917dd12a95fe97aa03826eef3004d979f0d784`
- `jarvis/__main__.py` / `2e24af83ac209bdfbdd5d7f806b087bcc80f272b`
- `jarvis/__init__.py` / `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51`
- `jarvis/core.py` / `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`
- `jarvis/daemon.py` / `e96c5e6f9fbbaab1dc9305a830b77d3122fa0169`
- `jarvis/supervisor.py` / `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`
- `jarvis/model.py` / `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`
- `dev/m04/observed_tool_use_fixture.py` / `5bcea08631cd2f4e9ad7a170fcc814abe6ff2a00`

**Ce que ça ne prouve pas.** C’est une liaison d’observation mémoire à la requête exacte du banc, pas un format d’attestation persistant, une autorisation, un contrôle temps réel sur iPhone, ni l’intégration d’un appel au worker documentaire. Un vrai consommateur doit vérifier l’identité d’exécution et la portée courante, pas déduire une preuve de l’égalité de contenu ou d’un succès rédigé. Destinataires M04/M03 ; performance et production non qualifiées.

[Reproduction indépendante](m06_check_l06_broker_revision.py), même résultat sur une deuxième paire de bacs jetables : `GIT_CONFIG_NOSYSTEM=1 python3 -IBS m06_check_l06_broker_revision.py RACINE_DES_SOURCES_EPINGLÉES`. Le script vérifie les onze blobs, n’accepte que des sources épinglées et ne lit aucune donnée projet ; les dépôts et bases d’essai sont créés par la fixture.
