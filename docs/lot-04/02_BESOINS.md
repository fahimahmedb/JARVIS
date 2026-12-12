# L04A — besoins
G01 : lire main et figer le SHA exact, distinguer ancien snapshot et état courant.
G02 : identifier contrat de tâche et contenu source par commit, blob Git et SHA256 ; pas de confiance dans un nom de branche.
G03 : refuser source modifiée, lien symbolique, sous-module, chemin hors catalogue, manifeste dupliqué ou invalide.
G04 : lecture bornée, pas de réseau ni hooks ; copie de travail non canonique.
G05 : fournir candidats structurés au superviseur sans admettre automatiquement de tâche. Détecter dérive de HEAD avant utilisation ; absence de source => BLOCK ciblé.
