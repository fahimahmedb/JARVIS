# Recette contrôlée M03 : trois mécanismes, une seule file DEV

Ce lot réunit sans modification les trois modules éprouvés séparément sur le moteur durci `140a8675` : migration STOP, contexte d’avis M02 et résultat documentaire négatif. Le [manifeste](controlled-delivery-pins.json) fixe leurs blobs exacts. La recette crée une seule base SQLite temporaire pour les projets synthétiques `alpha` et `beta`.

1. Le contrôleur réserve une seule pièce et un seul littéral pour `alpha`, puis calcule le nombre d’observations prévues avec le code de budget existant. Aucun avis n’autorise la lecture.
2. Un STOP suivi de RESUME invalide l’ancien contexte M02 malgré des champs visibles identiques. La demande dont l’issue est héritée et incertaine reste bloquée ; une tâche ordinaire jamais entamée produit l’unique reçu de succès.
3. Le contrôleur DEV exécute explicitement la seule demande documentaire déjà réservée. Zéro occurrence est vérifié et archivé, sans preuve de succès, nouvelle tentative, texte source ni clôture. Le rapport se relit après fermeture avec l’empreinte retenue hors base.
4. Si un STOP suivi de RESUME arrive après enregistrement et avant publication, le contrôleur renvoie exactement [ce résultat masqué](evidence/controlled-delivery-withheld.synthetic.json) : aucun compteur du rapport ou hash de contenu ne quitte la file.

```sh
python3 -B -m tools.m03_controlled_delivery_dev
python3 -B -m tools.m03_controlled_delivery_dev --interrupt-before-release
```

[Rapport synthétique de bon fonctionnement](evidence/controlled-delivery.synthetic.json). Les identités de tentative nouvellement créées changent à chaque recette ; c’est normal. **127 tests de non-régression passent ensemble**, couverture complète du service D04 et migration à partir de l’ancien moteur exact comprises. L’option `JARVIS_M03_TEST_LEGACY_CORE` et le blob ancien sont décrits dans [la procédure de migration](https://github.com/fahimahmedb/JARVIS/blob/d38bf64eec7d6efba7a0ad86470fbd53202599eb/dev/m03/LEGACY-STOP-UPGRADE.md).

La preuve de file et la preuve de lecture ne sont pas interchangeables. Le dossier, le modèle et la file de production ne sont pas sollicités, rien n'est installé ou déployé. Ce lot ne code pas l’avis M02 et ne prétend pas avoir exécuté un appel d’outil Qwen.

## Coupure réelle du processus au moment du résultat

Deux tests déclenchent un arrêt immédiat d’un nouveau processus éphémère au lieu de renvoyer une erreur simulée :

- **Avant le commit SQLite** : l’événement négatif vient d’être ajouté dans une transaction qui n’a pas été validée. Après la coupure, ni rapport archivé, ni sortie client, ni reçu de succès. Le worker ordinaire ne peut pas reprendre cet ordre réservé ; un Store rouvert ne peut pas le rejouer comme une nouvelle tentative.
- **Après le commit, avant la remise** : aucune sortie client et aucun reçu de succès. Le contrôleur d’essai, gardant séparément l’empreinte de son rapport, relit la preuve historique exacte après réouverture ; aucune nouvelle tentative n’est lancée.

```sh
python3 -B -m unittest -v tests.test_m03_controlled_negative_crash
```
