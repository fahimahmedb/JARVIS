# L07A — délégation locale à scope
Code/tests : a5f078c6f4546c7e3dd2ebe4051320c40e95ee09.
78/78 tests cumulés (5 L06A + 5 L07A depuis L05A). 5/5 ciblés, challenge RED puis GREEN sur récupération de bail hors capacité. PID 70259. Deux processus réels, scopes distincts puis chevauchants, un seul reçu par tâche, STOP, capacité et projet isolés. Workers déterministes sous même utilisateur, grants applicatifs, pas d'identité authentifiée ni de revue IA indépendante. Ne pas mélanger ordonnanceur global et workers scoped sans qualification. L07B dépend modèle et isolation réelle.
- l07-challenge-red.log: SHA256 7cd4f2b7a78f563ba8321ebead3bab3a697a5d336eafe7bd8cba14dd5893862b
- l07-focused.log: SHA256 ea3e5b4b7b27594ae063e1abd44d5075ababab2f2b270f794e704c151714079a
- l07-full-tests.log: SHA256 c2a7c4fc883b4e922bdc784a9ac353765ce17341433821fe526c363c751acbd1
