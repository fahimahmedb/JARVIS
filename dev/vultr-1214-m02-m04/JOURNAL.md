# Journal public expurgé — M02/M04, 24 décembre 2026

1. Reprise des spécifications et du contrat d'exécution: canonical main f133dc777404acd6ca827fddc4e7d1a28b7bf9ef; séparation des domaines de responsabilité M02/M04, transport M01, orchestration M03, interface M05 et expertise M06.
2. Conception BA/MOA: mapping de 89 exigences originelles avec cible, processus, data contracts, règles, erreurs, validation, dépendances. Aucun statut métier global promu.
3. Développement isolé: schémas stricts, outils/citations bornés, compaction sans perte et métriques, oracles finance/BA exacts; enveloppes futures à comparer et qualification indépendante préservée.
4. Recette DEV: 38 tests (27 composants + 11 extension), 12 cas fictifs préflight uniquement, un contrôle déterministe 180 lignes, vérification statique des schémas P0. Ni réseau, ni compte, ni appel modèle, ni modification du service livré.
5. Le travail de preuve d'usage réel, l'activation d'un fournisseur, la qualification d'endurance et l'intégration/déploiement sont hors de ce commit. Les données/fixtures sont synthétiques; les éléments privés n'ont pas été publiés.

6. Complément de conception mode vocal: VOC01–10, contrats M02/M04↔M03/M05, projection UI et garde brouillon/confirmation/interruption sans nouvelle autorité, 10 tests DEV, cumul 48. Aucune capture, synthèse vocale, inférence ou activation fournisseur. La recette voice iPhone demeure distincte.

7. Couverture complémentaire: 59 exigences M02/M04 et 47 mécanismes Astra avec décisions suspendues préservées, source canonique distinguée de source historique inaccessible. Score/rubrique et intervalles, calibration, réconciliation des preuves, coût humain, détection de répétition : modules DEV et 13 tests. Réutilisation volontaire limitée : jsonschema MIT déjà présent dans l'environnement de recette, 772 mutations en comparaison indépendante; aucun ajout runtime, aucun téléchargement. 65 tests DEV locaux au total, pas de qualification production.
