# Remise d’un avis M02 après le vrai readback signé (DEV)

[Entrée M04](https://github.com/fahimahmedb/JARVIS/blob/7027d406a230f1ab164e322d3c3084a519d665ef/dev/m04/authorized_decision_facts.py) et file native M03 (pack `7663408`) : le consommateur M02 prend le même reçu authentifié et relit les observations en cours de droit, après la fermeture du bail. La vue ne reçoit aucun identifiant privé d’exécution, aucune nouvelle tâche et aucun effet. Le [consommateur L06](authorized_closed_advice.py) ne confond pas deux résultats archivés contradictoires avec un conflit d’identité au sein d’une observation. Il peut vérifier une proposition, ou fournir une règle fermée **sur demande explicite** ; il ne substitue jamais le deuxième à une proposition refusée.

[Exécution](../../evidence/dot/m02-sable-oracle-20261217/authorized-closed-advice-readback.synthetic.json) : quatre futurs dossiers fictifs, un vrai réveil de worker puis relecture authentifiée après retrait du checkout. Tous gardent `7/19/3/3/3`, un reçu et un bail d’origine par cas, sans nouvelle lecture ni effet de la vérification d’avis. Première phase de test : l’assertion de mauvais reçu était appliquée à un cas compteur seul dont le reçu littéral est identique au nominal ; elle échouait. Le témoin correct exige deux identités distinctes **et** les mêmes comptes dans les cas avec avis. Aucun relâchement du consommateur.

| Cas | Avis déterministe admissible | Proposition bien formée mais fausse |
| --- | --- | --- |
| Test archivé positif sur `git.source` | Vérifier l’usage, sans le présumer | « Réconcilier » refusé, compteurs inchangés |
| PASS et FAIL indépendants | Réconcilier, avec les deux références résolues | « Vérifier l’usage » refusé, compteurs inchangés |
| Deux mentions opposées d’une même identité (`git.manifest`) | Abstention, contrôler l’identité ; aucun avis de réconciliation artificiel | Proposition masquée |
| Ancien résultat sans compagnon | Seuls les comptes sont disponibles | Aucun conseil ne peut être émis |

Le code historique [de décision L06](l06_tool_judgment.py) cesse aussi de ranger `IDENTITE_CONTRADICTOIRE` avec les conflits d’essais indépendants. La régression directe sur le sujet `git.source` est une mutation unitaire de vue, pas une nouvelle preuve native auth ; le cas `git.manifest` authentifié couvre le même principe sur le vrai readback. Une mauvaise tentative avec chiffres égaux et une fermeture de droit restent bloquées. Le conseiller ne donne aucun droit et la route M05 n’a pas été modifiée : lui transmettre seulement une version admise par sa chaîne. Pas de Qwen, d’Oracle, de corpus réel ni de déploiement. Reproducteur [ici](check_authorized_closed_advice.py) avec l’assemblage des deux pins M03/M04 ci-dessus.
