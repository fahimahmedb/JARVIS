# M01 — Exactitude du contraste de préambule, DEV hors hôte

Date : 2026-12-14. Base testée 57ce607b7d945dd13282e8048ce04f82a6b47f41.
Contrats : RG-CU03/CU05, T-CU03/T-CU04/T-CU05 (aucune qualification native). AGENTS.md 12397a638d28a5cbabcb914bbc6f001ba709659b. Le comparateur promet un seul facteur variant : contenu du premier message system, autres champs identiques. Une simple égalité Python peut confondre bool/int/float et +0.0/-0.0. Ce n'est pas la réserve connue du pin canonique des octets observés (#7708877029), qui reste inchangée.

## Preuves primaires

- Source entière initiale : `tools/m01_context_fixture.py`, Git 469c24918b1863a5d38f03f9c3a79b88230ed8c9, 22252 octets, SHA256 58dc0085d088f0e1c6ee7350fbf62a63709ffdb3bde69fba2cb7d72d7615a8e3. Transcription initiale erronée d'une ligne, corrigée avant exécution sur concordance Git.
- Test permanent ajouté : `tests/test_m01_preamble_exact.py`, bc181c9ecbde5984b31d8b6e51889d69ff9b718d, SHA256 722931c10ae4c2a020b1afe118ea0af4a7292294f6cc5dd02a530cfe5d7f88b3.
- RED (Python 3.13.5, 18:54:57Z) : 4 méthodes, 7 échecs de sous-tests, exit1. Chaque contre-exemple produit 2 appels au compteur substitut et 280 tokens économisés apparents. Cas nominal positif correct. Aucune requête native.
- REPAIR : seulement deux hunks. Rendre max_completion_tokens strictement int (comme max_tokens et la continuation) ; comparer les représentations JSON triées des deux corps gelés après neutralisation du seul préambule, au lieu de a != b.
- Candidat complet c2e571ccd6be8ce4da541a648ae98ae5d6c9b637, SHA256 2fe86175b995a858e95dd21390cfeac44a22c92cf791569dfbac288c488c6434.
- GREEN (18:55:10Z) : 4/4 méthodes, 7 contrastes adverses refusés avant tout appel substitut ; témoin préambule seul, ordre des clés différent et entier valide accepté, deux appels attendus, qualified=false. Exit0.
- Régression (18:56:41Z) : 35/35 méthodes au total, 0.355s, exit0, inclut les 4 nouvelles méthodes et les 31 anciennes (27+4). Fichiers anciens vérifiés Git 2b48d12fc743f714297eee339afad5144ddf8022 et 6200e804f3e44820818fae264bdc0bdf62f98614 avant exécution, une espace de transcription du premier fichier corrigée avant le test. Ne pas additionner 4+35 comme scénarios distincts.

Reproduction : `python -B -m unittest discover -s tests -p test_m01_preamble_exact.py -v` sur ancien puis nouveau code, puis les trois suites context_fixture, context_wire_pin, preamble_exact dans scratch isolé. Les journaux complets sont dans `terminal.json.gz.b64` (Git af9721bcf67d166907ffe2c73681985b1ba174b2), décoder base64 puis gzip puis JSON; entrées red.log (0d4814e6fa05f7a5f86a007bc03472caa857c13b), green.log (f60c945375ada581291a7ca97d5cda0652dfe280), regression.log (ed2a2058722f65951386f1ced46c1df293389265). Roundtrip local vérifié. Aucun compteur de tokens natif, modèle, réseau, hôte, nouveau droit, coût engagé, activation, modification ETAT ni seuil. Revue distincte requise avant décision de promotion; caller M02 et T-CU03 restent non admis/non exécutés. PASS_SCOPE_M01_PREAMBLE_EXACT_CONTRAST_DEV_ONLY.
