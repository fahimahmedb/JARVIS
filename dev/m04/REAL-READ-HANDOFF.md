# M04 — Contrat de remise pour une première lecture réelle (proposition)

Le pilote manuel est séparé du Store et du cycle M03. Conserver le refus actuel de toute origine autre que `fixture-only` dans le contrôleur DEV. Aucun bail, clôture, droit ni activation n’est créé par cette remise.

1. Figer côté opérateur le mode de lecture, la question, le commit canonique, le chemin et les deux empreintes Git/SHA-256 de chaque pièce, ses libellés, et le seuil. Remettre le SHA-256 du plan séparément, sans jeton dans le dossier. Format : [dossier ciblé](DOSSIER.md).
2. Pour une capture de confiance déjà autorisée, vérifier le plan et exécuter le pilote hors ligne seulement. Pour une lecture directement depuis le dépôt, exiger séparément une identité d’exécution attestée Contents/Metadata en lecture seule sur le seul JARVIS, et un accord lié à la demande exacte, sans déduire ce droit de l’identité du connecteur de développement. Un refus, un état inconnu ou un changement de scope arrête le passage.
3. Conserver les références et les affirmations séparément : relecture indépendante de l’empreinte du plan, des sources, des lignes LF et du sens, sans convertir une absence d’interrogation en preuve négative. Ne transmettre un résultat au circuit de décision que dans un futur parcours explicitement admis.

Contrôle de préparation au commit `f4c015a33d55eaba33e0dae5d721d2738740f29a` : sept blobs recalculés via le connecteur de développement, 696 062 octets, au moins une occurrence littérale pour chaque pièce selon la sélection ciblée, HEAD identique avant/après. Cela ne démontre ni une citation M06, ni l’identité d’exécution, ni un passage live.
