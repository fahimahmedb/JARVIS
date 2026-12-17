# Atlas : l’agent relit les critères, ne répète pas la décision du dossier précédent

Le vrai AIAgent de Hermes a traité un dossier fictif inédit, à partir de faits d’exigence, de test et d’usage. Son seul outil natif expose les états des critères et des références pour cette consultation, **pas** le total des réserves. Le fournisseur simulé construit une proposition à partir de ce retour. Le contrôleur ne publie que si les références de tous les points critiques sont celles effectivement observées et si le total concorde.

[Exécution observée](evidence/atlas-native-decision.json) : trois cas isolés, deux tours / un appel d’outil chacun.
- Dossier de départ : **quatre** réserves documentaires critiques.
- Dossier où l’usage de l’export a été ajouté par une observation distincte : **trois**, sans changement du reste.
- Même dossier modifié, mais la proposition conserve le vieux total « quatre » : **aucune publication**, même si ses références individuelles sont valides.

Une autre consultation des mêmes pièces ne peut pas emprunter les références éphémères de la première. Aucun de ces repères n’est exposé au lecteur public. Les sorties suivent les règles détaillées dans [le moteur de synthèse](EVIDENCE-SYNTHESIS.md). Quatre nouveaux tests unitaires passent. L’essai utilise Python 3.14.9, Hermes épinglé `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, un HOME jetable et aucun socket réseau. Fournisseur simulé, pas de Qwen, Oracle, pièces réelles ni service.

```sh
python3 -B -m unittest -v dev.m04.test_acceptance_decision
python3 -B -m dev.m04.native_acceptance_decision \
  --hermes-src "$HERMES_PINNED_CHECKOUT" --private-work-dir "$PRIVATE_SCRATCH"
```
