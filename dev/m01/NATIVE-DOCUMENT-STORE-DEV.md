# M01/M03/M04 — Recette DEV du lecteur dans le worker détaché

Le [reçu](native-document-store-dev-receipt.json) relie une lecture de fiche synthétique et la réponse du vrai Hermes au **ticket** de la vraie file et à sa génération. Le serveur modèle est intégralement simulé, aucun modèle ou serveur Oracle ne tourne. Le test vérifie l’étape de fonctionnement, pas le passage en production.

## Rejouer sur une composition privée isolée

Le [manifeste](NATIVE-DOCUMENT-STORE-DEV-PINS.json) donne tous les blobs. Copier chacun depuis son commit ; utiliser le chemin relatif du manifeste ou le `local_path` lorsqu’il diffère, et vérifier chaque blob avec `git hash-object` avant tout lancement. Garder les répertoires `jarvis/` et `dev/m04/`. Les deux scripts d’entrée et les trois modules clients du témoin sont à la racine de la composition temporaire.

Préparer un checkout Hermes propre et épinglé à `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, et un environnement privé CPython 3.14.9 avec ses dépendances officielles gelées (`uv sync --frozen --no-dev --no-install-project --no-build`). Le banc utilise Linux non administrateur et bloque les sockets IP du worker par `libseccomp.so.2`. Le `venv` n’a besoin d’aucune clé. Dans la composition privée :

```sh
JARVIS_DEV_HERMES_SRC=/chemin/checkout-hermes-epingle PYTHONDONTWRITEBYTECODE=1 \
  /chemin/venv-hermes/bin/python -B prove_native_document_store_fixture.py
```

Le chemin du checkout est utilisé en lecture seule. La recette crée une fiche **en mémoire** et trois nouvelles bases distinctes, chacune identifiable par `fixture_store_id`. Le ticket fictif est le même dans les trois cas, donc son identifiant de tâche stable répété n’autorise pas à associer des reçus provenant de dossiers de recette différents.

| Cas | Lecture et résultat |
| --- | --- |
| Nominal | Une lecture de fiche, deux réponses simulées, un reçu de file à la même génération. La preuve documentaire porte les empreintes exactes de la fiche et de la réponse. Sa réutilisation comme génération suivante est refusée. |
| STOP avant prise en charge | Aucune tentative, aucune lecture, aucun reçu. |
| STOP après la lecture, avant finalisation | La lecture a déjà produit une preuve isolée, mais la tentative est bloquée et **aucun reçu de file** ne sort. Ce n’est pas une preuve d’annulation de la lecture. |

Aucun document réel, état persistant, résultat sur iPhone, appel Qwen, unité système, Quant ou C2 ne fait partie de cette recette.
