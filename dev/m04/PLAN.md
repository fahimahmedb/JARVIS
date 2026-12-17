# M04 | Préparer une demande documentaire une fois, la rejouer hors ligne au même SHA

**Problème résolu.** Dans le pilote manuel, il fallait ressaisir le commit, les couples chemin/blob, les libellés, le seuil et la limite. Le mode « demande figée » dissocie la sélection approuvée de l’inspection : on relit un seul fichier JSON, on garde son SHA‑256 à part, puis le pilote le vérifie avant toute ouverture d’une source. Le reçu est partageable sans emporter de texte de document.

## Essayer sans préparer de données

À la racine de cette branche DEV, avec Git et Python 3.12 (bibliothèque standard, sans jeton) :

```sh
python3 -B -S -m dev.m04.run_plan
```

[Ce lanceur](run_plan.py) réutilise la [fixture des sept documents](SCENARIO.md). Il crée un dépôt Git temporaire, ouvre la demande éphémère au SHA‑256 attendu et appelle le vrai [point d’entrée](../../jarvis/m04_plan.py). Il efface ensuite ses propres fichiers temporaires. Il n’ouvre pas un projet réel. Ajouter `--json` pour voir exactement le reçu produit.

Résultat attendu : **4** contenus portant `L06=ADMIS`, **3** portant `L06=REFUSÉ`, **0** portant `L06=REPORTÉ` et **7** portant `L06`. Le pilote ne transforme pas ces écarts en décision. La fixture a gardé le SHA‑256 de demande `b13d38134aa8a27f6d696d837b360e6a0c0a6cbd4296bb0e43557af9bf88b357` et produit le SHA‑256 de résultat `5f19b55215fec72e84eb2d0349c26cca04bbc916e1710ccca50704aff4d0b906`.

## Préparer puis utiliser la demande hors ligne

Le JSON a exactement ces champs. Les valeurs d’exemple sont des marqueurs de forme et **ne ciblent pas un vrai objet Git** :

```json
{
  "schema": "JARVIS-M04-OFFLINE-PLAN/1",
  "repository": "fahimahmedb/JARVIS",
  "mode": "LOCAL_MAIN_ONLY",
  "commit": "SHA_GIT_DE_40_HEXADECIMAUX",
  "objective": "Rapprocher les deux libellés cités dans les pièces choisies.",
  "sources": [
    {"path": "docs/selection-a.md", "blob": "SHA_BLOB_A"},
    {"path": "docs/selection-b.md", "blob": "SHA_BLOB_B"}
  ],
  "queries": ["L06=ADMIS", "L06=REFUSÉ"],
  "minimum_contents": 2,
  "max_lines": 5
}
```

1. **Préparateur :** choisir le commit et les blobs exacts sur la source de confiance ; vérifier que le périmètre et le but sont autorisés. Donner à l’opérateur le chemin de la demande revue et son SHA‑256 attendu par un canal déjà approuvé. Ne pas adopter le SHA calculé sur un fichier inconnu juste pour le faire accepter.
2. **Opérateur :** fournir séparément une **copie locale de confiance** dont `main` est à ce commit. Exécuter :

   ```sh
   python3 -B -S -m jarvis.m04_plan --repo-root /chemin/de/la/copie \
     --plan demande-m04.json --expected-plan-sha256 EMPREINTE_REÇUE --texte
   ```

   Pour une capture de confiance déjà préparée, le mode de la demande doit être `HISTORICAL_CAPTURE_ONLY` ; passer `--capture /chemin/de/la/capture` au lieu de `--repo-root`. Le mode doit correspondre. La capture n’est jamais actualisée. Retirer `--texte` pour consommer le reçu JSON.

3. **Lecteur :** le reçu indique le commit, le SHA‑256 de la demande, les chemins/blobs réellement couverts, les bornes par libellé et les références LF. Le résultat ne contient ni extrait de source, ni chemin absolu, ni jeton. `result_sha256` est une empreinte sur le corps JSON sans ce champ, trié par clés, séparateurs `(',', ':')`, UTF‑8 sans échappement ASCII forcé. C’est utile pour comparer deux copies du même reçu, pas une signature ni une décision de JARVIS.

Deux à quatre libellés exactement, jusqu’à huit sources et au plus vingt lignes retenues par libellé et par source. Les deux premiers libellés sont comparés ; le premier ne peut pas être inclus dans le second, ni l’inverse. Les copies identiques comptent comme un contenu. Un octet de changement, un autre commit ou blob, un mode différent, un JSON au-delà de 16 Kio, une option non prévue, un lien symbolique ou une FIFO à la place du plan entraîne un refus, sans résultat partiel. Le contrat n’a ni URL, ni commande, ni jeton, ni chemin racine à suivre depuis le JSON. Les phrases choisies restent des données.

## Vérification

```sh
python3 -B -S -m unittest discover -s tests -p test_m04_plan.py -v
```

8/8 [méthodes ciblées](../../tests/test_m04_plan.py), 26/26 méthodes de régression du lecteur et du pilote (34/34 au total). Avant le nouveau module, la suite ciblée ne pouvait pas l’importer. Cas nominaux joués depuis le vrai point d’entrée et sur une capture locale d’essai, reçus déterministes, ouverture de deux fichiers choisis ni plus ni moins, refus avant lecture en cas de changement du plan, et refus sans sortie si la version ou le dernier blob ne correspondent pas. La commande de démonstration a aussi réellement produit le reçu ci-dessus.

Ce parcours ne vérifie pas l’identité qui donne la permission, ne transforme pas les libellés en vérité et n’admet pas un service ou une mission sur Oracle. Le rapport peut se lire dans un terminal ; aucun changement de l’archive Mac ou de l’interface iPhone. Un lancement M03, un nouveau droit ou une opération live exige sa propre autorisation et sa propre preuve.
