# Restituer une réponse sourcée sans remettre les pièces

**Question métier : « Dans le lot 06, est-ce que cinq tests réussis signifient que le système est activé ? »** Non. Le journal d’époque consigne cinq tests ciblés réussis. La livraison cite ce même journal : elle ne constitue pas un deuxième essai. Les pièces ne prouvent pas l’activation réelle. Cette réponse historique peut désormais être rendue sans exposer de chemins, d’extraits, de marqueurs de recherche ni d’empreintes des pièces.

## Deux usages distincts

1. **N’importe quel dossier déjà vérifié** : `python3 -B -m dev.m04.document_brief --expected-report-sha256 "$PIN_VERIFIE" < "$RECU"`. Le pin est le champ canonique `report_sha256` obtenu **séparément d’une source de confiance**. Le producteur peut être M03 (reçu manuel expurgé) ou M04 (cartes). La sortie ne répète pas les identifiants privés. Pour les cartes, une question devient Q01… et chaque contenu distinct devient P01… ; la ligne LF reste visible. Deux cartes portant sur le même contenu désignent la même pièce. Une ligne littéralement retrouvée n’est jamais présentée comme une conclusion sémantique. Absence, non-recherche et mauvaise pièce restent distinctes.
2. **Question métier du lot 06** : la CLI dédiée joint la [note métier déjà relue](https://github.com/fahimahmedb/JARVIS/blob/6cacc5a2b7dee914cb9aca1b2e46edb518f4d417/dev/m04/plans/L06-lecture-sourcee.md) au [reçu M03/M06 déjà expurgé](https://github.com/fahimahmedb/JARVIS/blob/ec2c11fc890ce5876ba882a8d6c22b2916c5426c/dev/m03/evidence/l06-manual-real-report.redacted.json). Les deux identités sont épinglées séparément. La réponse éditoriale prédéfinie ne s’invente pas à partir du nombre d’occurrences. On peut demander le périmètre, les tests ou l’activation ; sans sélection les trois réponses sont émises. Si l’un des deux artefacts change ou manque, aucune réponse n’est produite.

Depuis un clone privé qui contient ces deux commits :

```sh
TMPDIR=$(mktemp -d) || exit 1
export M04_L06_REVIEW="$TMPDIR/l06-reviewed-note.md"
export M04_L06_RECEIPT="$TMPDIR/l06-redacted-receipt.json"
git show 6cacc5a2b7dee914cb9aca1b2e46edb518f4d417:dev/m04/plans/L06-lecture-sourcee.md > "$M04_L06_REVIEW"
git show ec2c11fc890ce5876ba882a8d6c22b2916c5426c:dev/m03/evidence/l06-manual-real-report.redacted.json > "$M04_L06_RECEIPT"
python3 -B -m dev.m04.l06_review_answer --review "$M04_L06_REVIEW" --receipt "$M04_L06_RECEIPT" --question tests
```

Utiliser un dossier temporaire **privé et neuf** pour `TMPDIR`. Seuls deux artefacts dérivés sont requis, pas les sept pièces originales. Le résultat réel observé indique 7 documents et 18 références, et cite **R02** pour la réponse aux tests. L’option `--private-reference R02` substituée à `--question tests` permet au lecteur habilité de retrouver la note, sa révision et sa ligne 8. La note contient les liens vers les pièces d’origine. Pour une carte Qnn, l’option correspondante du premier outil résout directement la pièce et la ligne dans le **même** rapport épinglé. Aucune sortie du mode privé ne doit être transmise au téléphone ou à un tiers par défaut.

## Vérification

```sh
python3 -B -m unittest -v dev.m04.test_document_brief dev.m04.test_l06_review_answer dev.m04.test_evidence_cards dev.m04.test_document_canary
```

Lors du passage DEV, avec les deux variables ci-dessus : **34/34 tests**, dont 15 nouveaux. Trois des nouveaux tests exigent les deux vrais artefacts dérivés et sont explicitement ignorés s'ils sont absents. Tests des producteurs inchangés : 8 cartes et 11 parcours de canari. Les tests exercent les limites, l’anti-confusion de reçu, le refus d’un fichier altéré, les coordonnées, le regroupement des références et l’absence d’identifiants privés dans la vue courte. Le résultat historique a aussi été reproduit en lançant réellement la CLI.

**Portée.** Le rapport générique renvoie des catégories et des références, pas une analyse libre du dossier. Les trois réponses du lot 06 sont une restitution éditoriale préétablie des constats relus, pas une nouvelle analyse automatique. La vue courte laisse intentionnellement visibles les conclusions, les nombres et, pour les cartes, les numéros de ligne : elle est destinée au destinataire autorisé du dossier, pas à une publication ouverte. L’empreinte lie un contenu, elle ne garantit pas la fiabilité du fournisseur et n’accorde aucun droit. Ni publication sur le canal privé, ni file autonome, ni qualification du modèle ou de la production.

## Sélection d’une citation dans plusieurs vues

Les libellés lisibles Q01 ou R02 sont locaux à une vue : ils ne constituent pas une identité globale. Pour un futur écran qui possède plusieurs résultats, `dev.m04.citation_view.CitationView` sépare l’intitulé lisible de la sélection logicielle. La vue associe des jetons aléatoires éphémères à ses références, en mémoire seulement. Ouvrir une nouvelle vue, même avec le même reçu, ne réutilise pas les sélections. Une sélection d’une autre vue, un simple Q01 ou un jeton d’une vue fermée sont refusés. Les cartes sans source n’ont pas de sélection.

```python
view = CitationView.from_l06(note_bytes, receipt_bytes, question="tests")
try:
    visible = view.display()
    selection = visible["reponses"][0]["selection"]  # référence opaque à garder côté application
    assert view.citation(selection) == {"reference": "R02"}
finally:
    view.close()
```

`citation()` ne divulgue pas de chemin ; `private_locator()` est une méthode locale séparée à réserver à un lecteur déjà habilité. Les jetons ne sont ni des permissions ni un protocole réseau. Ne pas les afficher comme du texte ; ne pas relier la méthode privée à un écran utilisateur. Une vue fermée ne conserve pas de correspondance. La fermeture ne révoque pas les octets déjà copiés par un destinataire.

**Contrôle complémentaire :** ajouter `dev.m04.test_citation_view` à la commande de tests. 38/38 exécutés, dont 4 sur la sélection par vue (deux résultats différents, deux affichages d’un même résultat, mutation d’une sortie, fermeture, vrais artefacts du lot 06). Le test local de sélection ne constitue pas un essai Safari/iPhone ni une vérification d’identité.
