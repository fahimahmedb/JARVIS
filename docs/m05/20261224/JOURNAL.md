# Journal de reprise M05 · conception iOS native
Date : 2026-12-24. Statut : CONCEPTION, pas mise en service.
Base GitHub main `f133dc777404acd6ca827fddc4e7d1a28b7bf9ef`. Branche dédiée M05. Aucun changement de main ni déploiement.

## Périmètre et reprises
- Reprise des spécifications et du contrat iPhone historiques, du mandat et de la roadmap. Conserver les protections, preuves et ancres des travaux antérieurs.
- Conception native iOS prioritaire ; quatre espaces Conversation, Projets, Atelier, Profil, plus futur mode immersif d’accès volontaire. Aucun choix esthétique imposé, aucune compilation avant validation propriétaire.
- Base de conception privée vérifiée structurellement : 44 spécifications, 184 états, 769 gestes/transitions et 628 identités tracées (609 + 19 décisions). Les 184 états sont 25 candidat/partiel, 138 futur, 21 garde. Ce résultat n’est pas une preuve d’exécution mobile.
- 25 contrats logiques de projection UI raccordés aux 10 objets de projet et 13 interfaces natives identifiées dans la source candidate isolée. 13 identités source R6 vérifiées ; delta scratch distinct, pas de déploiement.
- 259 mentions historiques M05 ou partagées ont un rapprochement de conception distinct ; toutes sources et statuts originaux conservés, aucune promotion, aucun effacement sémantique présumé. Les anciennes preuves WebKit/Safari ne qualifient pas la nouvelle application native.
- Projections cibles : Oracle service durable, Hermes archive originale, contrôleur natif seul autoritaire, Qwen local faible risque et DeepSeek distant candidat non activé ; aucun accès direct au moteur depuis iOS, aucune bascule payante.
- Gardes : droit actuel, réception/effet distincts, mêmes identités, absence de rejeu sur résultat incertain, STOP global/projet et quiescence distincts, prix/catalogue/facture séparés, absence de donnée inconnue imprimée comme zéro.

## Preuves et limites
Contrôle structurel de correspondances et fixtures de conception uniquement ; aucun test iOS physique du nouveau design. Aucun appel de modèle, aucun build, aucune installation, aucun changement de compte, aucun secret ou données privées publiés. Les sources opérationnelles / résultats sensibles sont exclues de ce journal public.

## Suite
Compléter le raccord aux composants natifs de la branche candidate sans créer une seconde file ou autorité. Préparer SFD, états, règles et critères du mode immersif distinct et sa revue BA/UX avant implémentation. Préserver les IDs existants et publier des deltas explicites, sans gonfler la couverture.

## Reprise suivante · immersion et raccord fonctionnel (conception)
- Dossier de mise en relation des 25 contrats avec 13 interfaces candidates : `1dda3e9b06cecbd36b6571ffa13f5a9791b78f25`. Les preuves historiques privées ne sont pas publiées, aucune des mentions n'est promue en état qualifié.
- Delta immersion distinct `9a2f4f9eda7180ab8b1ffc60763e30ae4a50de60` : 8 SFD S44–S51, 10 exigences nouvelles, 16 états, 66 transitions et 3 gardes universelles prioritaires. Quatre contrats voix logiques, 13 états d'origine réutilisés. Baseline 44/184/769/628 inchangée. Total proposé si validé 52/200/835/638.
- Parcours, phases de lecture natives, recette future 20 cas, choix natifs et alternatives open source documentés `1bf7c478da4085aaec42c881f3266149314ab765`. Deux planches filaires originales couvrent accueil et 16 états : `b0ea37334b97b79908211b3bc337ea624a792f30`, `fc1d4d905a285a0404caecd01c776b215b833ace`. Palette et design détaillé non imposés.
- Tests structurels locaux 18/18 `7ff04b68aa9f4c5453444a4635bec6867b00c21f`. Fixtures antérieures de projection UI 24/24 (l'état UNKNOWN ne dévoile pas une réponse intermédiaire). Tests métadonnées vocales candidat séparés 20/20 : fermeture de l'interface et interruption locale ne génèrent pas d'annulation d'une mission admise; lecture originale nécessite geste ou consentement explicite. Ce ne sont ni des tests audio ni des tests sur iPhone.
- Écart résolu au niveau du contrat candidat: retour sur le même identifiant et reçu au premier plan, STOP global distinct et ciblé indisponible sans route autorisée, aucune synthèse spontanée hors préférence validée, capture volontaire et premier plan seulement.
- Recommandation conception: SwiftUI natif; voie Speech locale seulement si capacité attestée; lecture locale sous droit. Rive/Lottie évalués sans incorporation; dépendances et poids externes non installés. Si une solution locale langue/appareil ne peut être attestée, mode texte.
- Prochaine preuve avant développement: validation de design, contrôle préparation iPhone/SDK, raccord contractuel de lecture native, tests de confidentialité et permissions; recette réelle distincte avant tout GO de distribution. Aucune action sur le service ou sur le moteur n'a été exécutée.
