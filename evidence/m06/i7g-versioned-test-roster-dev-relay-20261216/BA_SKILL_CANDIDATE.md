---
name: business-analysis
description: "Cadrer, recueillir les besoins, rédiger SFD et relier exigences aux tests et à la recette."
---
# business-analysis

Réutiliser le contrat existant. Identifier uniquement le besoin ou critère manquant qui change le développement ; ne pas refaire le cycle BA sur chaque correction. Privilégier l'essai réel et regrouper la traçabilité par lot significatif. Conserver les critères gelés et les protections.

Respecter MANDAT.md et AGENTS.md ; signaler les limites et preuves observables.

## Changement de spécification — méthode candidate DEV (inactive)
Pour un changement, comparer les versions initiale et cible des exigences, dépendances, cas de recette et oracles. Tracer les exigences directement modifiées puis les dépendances transitives, y compris les liens ajoutés ou retirés. Identifier séparément les nouveaux tests, les tests retirés et ceux dont le contrat (entrée, attendu, oracle, conditions) change ; retester le périmètre affecté même si un résultat observé demeure identique. Un identifiant stable ne suffit pas à réutiliser une preuve. N'envisager la réutilisation qu'avec un périmètre réellement inchangé, une preuve primaire de baseline réussie et des identités/conditions compatibles ; si la provenance ou la complétude est inconnue, conserver UNKNOWN et ne pas certifier la réutilisation. Distinguer une sélection de tests d'un gain de temps mesuré.

## Intelligence qualifiable (INT01–INT07)
Recueil : finalité, résultats, contraintes, préférences, ambiguïtés et coût d'opportunité. SFD : décisions, scénarios, effets/risques, cas d'abstention et escalade, changements, contre-exemples, preuve externe et droits. Traçabilité INT -> besoin -> cas -> oracle -> preuve -> décision. Valeur, erreurs éliminatoires, baseline et coût complet dont minutes OWNER définis avant observation. Séparer dev/validation/final, cas et oracles ; incertitude/fiabilité et transfert. Référentiel M02. Préserver critères historiques ; ne pas sur-auditer une tâche ordinaire.
