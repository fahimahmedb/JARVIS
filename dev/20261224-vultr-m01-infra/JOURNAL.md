# Journal M01 — transport et plateforme (24/12/2026)

Branch: dev/20261224-vultr-m01-infra ; base main f133dc777404acd6ca827fddc4e7d1a28b7bf9ef.

## Lot 1 — transport isolé
- Objectif : fournir une couche de transport exact-free Vultr, explicitement inactive en production, pour le contrat natif JARVIS, en évitant toute file/ordonnanceur concurrente.
- Source : documentation officielle [Messages](https://api.vultrinference.com/docs/reference/create-message), [alias strict](https://api.vultrinference.com/docs/workflows/claude-code), [usage](https://api.vultrinference.com/docs/reference/get-usage), [SKU](https://api.vultrinference.com/docs/models/deepseek-v4.1-flash-1214%3Afree).
- Résultat : parser de streaming strict, identité exact catalogue/response, route TLS sans proxy/redirect, état native authority début/mark/settle, réserve, usage compte rapproché, no replay, preuve prix catalogue zéro distincte du coût facturé. Outils proposés jamais exécutés par transport. Clé FD owner-private, aucun secret en argv/env/log. Enfant local borné avant egress, arrêt local distinct annulation distante.
- Tests reproductibles : `cd dev/20261224-vultr-m01-infra && python3 -B test_vultr_transport.py`; fixtures SQLite + fil synthétique/no network + vrai subprocess factice. La variante publique ne contient aucun reçu utilisateur ni donnée de compte.
- Contre-exemple corrigé : counters auxiliaires manquants, index bool SSE, cache_creation explicit null ; comparaison canonique usage, timeout mural, troncature connue distincte UNKNOWN.
- Limites : route live désactivée par défaut ; code pins ne remplacent pas staging OS immuable ; egress/secret custody/authority native doivent être qualifiés ; aucun SLA, aucune garantie facture, aucune qualification ARM ou activation. Aucun appel modèle, push main, fusion ni déploiement.

## Prochain raccord
Un seul consommateur natif détenu par son auteur. Qualification de l'interface et recette réelle exigent preuves/autorisation propres. Le paquet plateforme et SFD public expurgé suivront sur cette branche. Les preuves historiques privées restent conservées séparément.

## Lot 2 — staging et contrat vocal (isolé)
- Plateforme: paquet déterministe, deux pins indépendants, limité en taille et à des membres ordinaires, plan de ressources, status séparé de l'activation, staging neuf et privé; 14 tests hors ligne.
- Voix: contrat metadata seulement, entrée volontaire visible, buffer borné, classification avant handoff, approbation explicite du brouillon édité par digest, local-first, lecture textuelle dégradée, annulation locale vs effet distant UNKNOWN, fermeture/révocation et mouvement réduit; 18 tests hors ligne.
- SFD publique prospective P01–P08/V01–V10; documents historiques privés inchangés. Aucun audio, STT/TTS ni service activé.
- Reproduction : `python3 -B test_platform_package.py` et `python3 -B test_voice_infra_contract.py`. Un build public s'effectue dans un nouveau fichier choisi; la vérification requiert des pins obtenus indépendamment et ne permet pas l'activation.
- Le code de transport reste le lot1; aucune nouvelle dépendance. Le paquet n'est pas un déploiement ni une preuve ARM. Le stockage de sauvegarde, la reprise, l'autorité native et la disponibilité restent à qualifier. Aucun appel fournisseur.

## Rectification voix issue de la revue consommateur
- Un changement d'écran, une fermeture, une révocation ou une interruption locale arrête audio/lecture uniquement et détache le tour sans envoyer de STOP natif. L'effet admis peut continuer.
- Un STOP ciblé est une action séparée, explicite, seulement si la route possède une qualification effective. Aucune présomption de terminaison distante.
- Reçu vérifié : lecture prête uniquement, geste ou préférence explicite de session avant demande TTS, état SPEAKING réservé au véritable événement de lecture.
- 20 tests voix hors ligne désormais, remplace le verdict 18 précédents; pas de runtime vocal.

## Lot 3 — staging pin-based et réutilisation ciblée
- `release_stage.py` vérifie les pins source fournis par auteurs, refuse inventaire non épinglé, supporte chemins imbriqués; lecture de l'archive UNE fois, vérifie les mêmes octets que ceux matérialisés. Nouveau répertoire privé, aucun écrasement, marqueur NOT_ACTIVATED final. Limite: OS propriétaire et absence d'adversaire même UID restent prérequis, pas d'activation, aucun service.
- 16 tests isolés, dont pin altéré, path conflict, lien, duplicate, destination existante, archive lue une fois. Le répertoire partagé est refusé.
- `OSS-SCREENING.md`: priorité aux composants natifs et existants, 4 projets libres avec versions et commit/licences observés, risques de sécurité et licence, recette proposée; aucune dépendance/import tiers ajouté. La restauration reste propriété du même consommateur natif et de son auteur historique, pas de second mécanisme concurrent.
- La correction voix porte les tests du composant à 20, bilan M01 direct 36+14+20+16=86 hors ligne, pas de double comptage avec tests consommateurs.
