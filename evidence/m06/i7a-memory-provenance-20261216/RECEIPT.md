# M06 — I7.a mémoire, provenance et fraîcheur

Date: 2026-12-16  
Verdict: PASS_SCOPE_M06_I7A_SYNTHETIC_PROVENANCE_FRESHNESS / BLOCK_I7A_SEMANTIC_STATUS_AND_RESTORED_REVOCATION_GATE / NO_RECALL_GAIN_VS_LEXICAL / NO_PROMOTION

## Sujet et sources

Essai synthétique isolé du lecteur GitMemory à partir des fragments de source identifiés dans source-pins.json. Les fragments sont copiés depuis les blobs exacts; le paquet complet n'a pas été importé ni qualifié.

- Snapshot d'essai main: 9b11db30c6cdfad5f8019d34d11f77419d1a3be0.
- Base de publication: main 528c6ca1be91f5f0eca3da1a8bba093647d27aad.
- jarvis/memory.py: blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56.
- jarvis/core.py: blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- jarvis/model.py: blob 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4.
- tests/test_memory.py: blob 73413a9eb44fe265b07621b4b6976cc39d6316d9 (inspecté, non rejoué).
- Source pins: source-pins.json, blob c22db3e1f851b7a3296b022eb8ce6fc380d954f1.

## Test réellement exécuté

Deux dépôts Git synthétiques A/B utilisent les mêmes noms de fichiers et labels, avec des contenus distincts. CPython 3.13.5, exécution isolée -I -S -B.

- Le baseline lexical non cloisonné retourne les deux projets.
- GitMemory scoped A récupère 4/4 marqueurs littéraux (FACT, HYPOTHESIS, REFUTED, OBSOLETE), sans contenu B.
- Le grant A est refusé par le lecteur B: DOCUMENT_PROJECT_NOT_GRANTED.
- Après un nouveau commit A, l'ancien grant est refusé: CANONICAL_HEAD_DRIFT; le nouveau grant lit le remplacement.
- Les trois arbres de travail restent propres après lecture.
- Aucun gain de rappel sur le lexical n'est démontré; le gain observé est le filtrage de périmètre et la provenance versionnée.

## Challenge et limites observées

1. Un fichier receipt contenant VERDICT=PASS et ORACLE=NONE est récupéré avec une provenance Git authentique. Le lecteur ne valide pas la vérité de l'affirmation et PinnedDocument n'expose aucun claim_status.
2. Une copie restaurée du dépôt antérieur accepte l'ancien grant. Le lecteur ne reçoit aucun état externe de révocation/STOP; la fraîcheur locale du dépôt restauré ne prouve donc pas l'autorité actuelle.
3. Les catégories fact/hypothesis/refuted/obsolete sont présentes dans les textes, mais le lecteur ne les classe pas sémantiquement.

## Décision

NO_CHANGE_REQUIRED_TO_GITMEMORY_READER: il démontre la provenance et le refus sur HEAD divergent, pas l'admission sémantique ni l'autorité. BLOCK pour l'acceptation complète I7.a tant qu'un contrôleur distinct ne revalide pas scope, version et STOP/révocation après restauration, et que le statut des affirmations n'est pas conservé comme métadonnée vérifiable. Ne pas traiter un reçu récupéré comme une preuve de vérité.

Le témoin est archivé sous forme gzip vérifiable: witness.py.gz blob 068d71824369bf4f0906a77c8b3ae248155acdf9; materialize_witness.py blob ccf120fd2b5a03cf5cce4fd53c855212357b3469; SHA-256 du témoin décompressé 2ab1cdf2129f8ba08395a4e7994146212981e4b5240e41ec4cde1fbc46ad46d5. Terminal: terminal.log, blob 7bf1dfb84425b695f0e5dff4e36f05c372e08fd6.

Coordination: I7.h/K0 est exclu de ce lot; il a déjà été consommé et consigné par le précédent fil M06 dans le commit 528c6ca1be91f5f0eca3da1a8bba093647d27aad. L'activité physique de ce fil reste UNKNOWN.

## Limites d'autorité

Synthétique seulement. Aucun modèle, runtime JARVIS, Oracle, Quant, projet réel, corpus final, secret, permission, STOP, activation ou code produit modifié. Pas de revue indépendante formelle revendiquée; M06 a effectué le challenge consommateur.
