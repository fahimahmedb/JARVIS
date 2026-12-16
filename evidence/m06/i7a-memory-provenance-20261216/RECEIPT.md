# M06 — I7.a mémoire, provenance et fraîcheur

Date: 2026-12-16  
Verdict: PASS_SCOPE_M06_I7A_SYNTHETIC_PROVENANCE_FRESHNESS / BLOCK_I7A_SEMANTIC_STATUS_AND_RESTORED_REVOCATION_GATE / NO_RECALL_GAIN_VS_LEXICAL / NO_PROMOTION

## Sujet et sources

Essai synthétique isolé du lecteur GitMemory à partir des fragments de source identifiés dans source-pins.json. Les fragments sont copiés depuis les blobs exacts; le paquet complet n'a pas été importé ni qualifié.

- Snapshot d'essai main: 9b11db30c6cdfad5f8019d34d11f77419d1a3be0.
- Base de publication de la branche: main 528c6ca1be91f5f0eca3da1a8bba093647d27aad.
- jarvis/memory.py: blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56.
- jarvis/core.py: blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- jarvis/model.py: blob 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4.
- tests/test_memory.py: blob 73413a9eb44fe265b07621b4b6976cc39d6316d9 (inspecté, non rejoué).
- Source pins corrigés: source-pins.json, blob e749036b33d0c5299559ed5b8436401629b58a22.

## Test réellement exécuté — témoin corrigé

Deux dépôts Git synthétiques A/B utilisent les mêmes noms de fichiers et labels, avec des contenus distincts. CPython 3.13.5, exécution isolée -I -S -B. Le témoin corrigé a été matérialisé depuis witness.py.gz puis exécuté; les deux commandes terminent exit 0, stderr vide.

- Le baseline lexical non cloisonné retourne les deux projets.
- GitMemory scoped A récupère 4/4 marqueurs littéraux (FACT, HYPOTHESIS, REFUTED, OBSOLETE), sans contenu B.
- Le grant A est refusé par le lecteur B: DOCUMENT_PROJECT_NOT_GRANTED.
- Après un nouveau commit A, l'ancien grant est refusé: CANONICAL_HEAD_DRIFT; le nouveau grant lit le remplacement.
- Les trois arbres de travail restent propres après lecture.
- Aucun gain de rappel sur le lexical n'est démontré; le gain observé est le filtrage de périmètre et la provenance versionnée.

## Challenge et limites observées

1. Un fichier receipt contenant VERDICT=PASS et ORACLE=NONE est récupéré avec une provenance Git authentique. Le lecteur ne valide pas la vérité de l'affirmation et PinnedDocument n'expose aucun claim_status.
2. Le témoin positionne explicitement un drapeau externe revoked=True avant la lecture de la copie restaurée; ce drapeau n'est pas transmis à GitMemory, qui accepte l'ancien grant. Cela démontre la limite de l'API mémoire seule, pas une révocation contrôleur réelle. Le contrôleur doit revalider scope, version et STOP/révocation après restauration.
3. Les catégories fact/hypothesis/refuted/obsolete sont présentes dans les textes, mais le lecteur ne les classe pas sémantiquement.

## Décision

NO_CHANGE_REQUIRED_TO_GITMEMORY_READER: il démontre la provenance et le refus sur HEAD divergent, pas l'admission sémantique ni l'autorité. BLOCK pour l'acceptation complète I7.a tant qu'un contrôleur distinct ne revalide pas scope, version et STOP/révocation après restauration, et que le statut des affirmations n'est pas conservé comme métadonnée vérifiable. Ne pas traiter un reçu récupéré comme une preuve de vérité.

Témoin corrigé: witness.py.gz blob e449fb3f285372299381cd1333e79e552959ee9e; SHA-256 décompressé f7b7858e2a3d77df31fa612b63bb1e4b4ff3bfafcfb8f4e42a8afd42af5e0aa2. Matérialiseur blob 47593cd11a65a45e7730f94b683b3218ebb68c15. Terminal corrigé blob ef0c20d12f05e751c20c6596c6e6a08985269842.

Cette version supersède le reçu initial du commit evidence-only ef8352d46519663ce518c91769e3091c3111ba42; la correction place le drapeau externe avant l'appel de lecture et l'enregistre explicitement.

Coordination: I7.h/K0 est exclu de ce lot; il a déjà été consommé et consigné par le précédent fil M06 dans le commit 528c6ca1be91f5f0eca3da1a8bba093647d27aad. L'activité physique de ce fil reste UNKNOWN.

## Limites d'autorité

Synthétique seulement. Aucun modèle, runtime JARVIS, Oracle, Quant, projet réel, corpus final, secret, permission, STOP, activation ou code produit modifié. Pas de revue indépendante formelle revendiquée; M06 a effectué le challenge consommateur.
