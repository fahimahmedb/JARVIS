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
