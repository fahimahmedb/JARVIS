# M05/R07 — Ne pas confondre un test négatif et une preuve de test manquante

À chiffres égaux, deux réponses sont utiles au destinataire : expliquer l’échec archivé
avant de refaire le test, ou rechercher une preuve de test qui n’est pas établie dans le
périmètre et faire un test si aucune preuve n’est disponible. L’affichage ne dit pas que
l’outil est opérationnel ou qu’il n’a jamais été testé.

- **Échec consigné** : une seule justification, le vrai résultat archivé TEST/FAIL pour
  `git.source`. Ni résultat positif ni action automatique.
- **Test non établi** : une seule justification de type PLAN, qui atteste la spécification
  de `git.source`, pas son exécution. Le renvoi à un vrai résultat de test concernant
  **un autre outil** ne se substitue pas au plan : le banc retire l’avis et conserve
  uniquement le comptage attesté.
- Dans les deux cas, la suppression du droit au moment de la remise donne la vue neutre
  sans compteurs et sans ancienne recommandation.

Le [reçu M05](documentary-test-gap-view-receipt.json) est tiré des deux vrais compagnons
produits après travail de processus séparés, retrouvés via la lecture signée M03 après
retrait de la source synthétique. Le banc produit et valide les liens HTML ; les alias
internes et le texte du producteur ne sont pas injectés dans le cadre. Les deux compteurs
restent strictement **7/19/3/3/3** et les bases restent identiques. Les huit contrôles
précédents de remise ont également réussi.

Reprendre la même recette M03 (voir [raccord au vrai réveil](NATIVE-BROWSER-HTTP-DEV.md)),
en prenant les trois sources producteur M04 à
[`16d050e`](https://github.com/fahimahmedb/JARVIS/blob/16d050e60a5938ae6935c4d61db82862c6dd73d7/dev/m04/evidence/first-documentary-test-gap.synthetic.json)
(plutôt que c080e55 pour ce cas). Le banc contrôle les blobs avant exécution. Depuis une
copie DEV locale :

```sh
python3 -B dev/m05/lease-readback/test_documentary_test_gap_view.py
```

Pas de nouvelle mesure WebKit ou iPhone pour ces deux nouveaux textes, ni transport réel,
action opérateur, modèle, STOP réel, modification d’autorité ou déploiement.
