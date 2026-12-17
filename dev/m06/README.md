# M06 · Revue d’une tentative documentaire D04 (DEV)

**À utiliser dans un processus DEV isolé, sans service partagé.** Le consommateur n’acquiert pas de bail, n’ouvre pas de projet, ne crée aucune source, n’écrit aucun reçu et ne décide jamais de la clôture. Ce n’est pas une qualification du produit. Le contrat porte uniquement sur des données synthétiques.

## Point de raccord

Dans le contrôleur M03, conserver le paquet issu de **la même exécution** M04 et les octets déjà vérifiés, par chemin. Ne pas prendre l’identité ou la consigne dans le paquet. Sur [le module M04 sélectionné](https://github.com/fahimahmedb/JARVIS/blob/d6364ae4ad86954996f2dd42e1f455168338fcc0/jarvis/m04_mission.py), le passage s’écrit :

```python
from jarvis.m04_mission import review_inputs
from jarvis.m06_review import review, check_review

handoff, wires = review_inputs(packet)
receipt = review(handoff=handoff, wires=wires, sources=prepared_sources,
                 current=observe_current_attempt, expected=held_attempt)
# Dernière vérification avec l'autorité M03 et persistance du digest
# avec l'identité de cette tentative, dans la transaction du contrôleur.
# Une copie lue plus tard ne fournit jamais elle-même son propre ancrage.
check_review(reloaded_receipt, handoff=reloaded_handoff,
             expected_sha256=independently_retained_review_digest)
```

- `held_attempt` contient exactement `project, task_id, request_digest, objective_version, generation, owner, profiled_fence_sha256, attempt_id`. Le contrôleur conserve séparément l’identité unique de tentative (64 chiffres hexadécimaux minuscules), le bail et la référence profilée. Ni nom de rôle ni égalité de contenu ne prouvent une tentative.
- `observe_current_attempt()` relit réellement l’état de cette tentative, ses droits, le projet, l’objectif, la révision, le bail, le profil et les STOP. Il renvoie les huit champs courants plus `active=True` et `stop=False` si la vérification aboutit ; sinon il refuse ou renvoie un état incompatible. Un simple écho ne prouve rien. La révocation après le retour reste à protéger dans la transaction du consommateur.
- `prepared_sources` et `wires` sont des dictionnaires chemin → octets. Les empreintes de requête, le plan ordonné et le profil sont recalculés. Chaque flux est reconstruit avec les pages du document entier, y compris si aucun résultat n’est fourni. Le lecteur ne prend jamais les citations d’un ancien avis. Le profil de citation utilise le vérificateur de texte natif déjà livré avec les sources locales Hermes ; exécuter hors service partagé, car le module de référence importé modifie le chemin de recherche Python du processus.
- `DEV_TEXT_REVIEWED` ne signifie pas que chaque document a pu être cité. Le champ `review_status` de chaque chemin distingue `BOUND_TEXT_ONLY` (une citation littérale non ambiguë, pas une preuve de vérité), `NO_LITERAL_MATCH` (aucun terme trouvé) et `NOT_REQUESTED` (aucun terme demandé). Ces deux derniers cas n’ont aucune citation. Une correspondance sans citation recevable, une omission de chemin, un STOP ou un changement du contexte entraîne `ReviewError` (ValueError), sans avis partiel. `all_cited` ne remplace jamais l’évaluation de pertinence, la preuve de lecture humaine ou l’autorisation. Le reçu ne contient ni extrait ni texte de la requête.
- `check_review` compare l’intégrité du reçu à son empreinte indépendante et au paquet détaché. `review_sha256` est le SHA-256 du JSON canonique UTF-8 du reçu sans ce champ. Ce n’est ni une signature, ni une preuve de fraîcheur. Un paquet archivé sans témoin de lecture ne prouve pas qu’un bail vivant a fait la lecture.

## Copie restaurée

`check_restored_review(receipt, handoff=handoff, current=read_external_anchor)` est une comparaison **hors dispatch**. La fonction de rappel doit fournir, indépendamment de la copie, les huit mêmes champs historiques, `review_sha256` et l’état **actuel vérifié** : `stop=False`, `authority_current=True`, `lease_invalidated=True`, `post_snapshot_effects="RECONCILED"`. L’ancrage est relu avant et après. Une preuve absente, modifiée ou inconnue bloque. Même si la copie correspond, `DEV_ARCHIVE_MATCH_ONLY` laisse `resume_allowed`, `replay_allowed` et `authority_granted` à faux. Il ne faut pas fournir ces valeurs par défaut ; le composant ne résout pas la lignée, les droits ou les effets à la place du contrôleur.

## Vérification reproductible

Depuis cette branche, en processus local jetable sans réseau, sans accès à un compte ou à une machine du projet :

```sh
python3 -B -m unittest discover -s dev/m06 -p test_m06_review.py -v
```

[Journal](terminal.log) : 14 méthodes de test, aucune omission. CPython 3.12.16, SQLite 3.55.0, `-I -S -B` avec modules chargés en mémoire à partir des 12 blobs de [la base](https://github.com/fahimahmedb/JARVIS/tree/f4c015a33d55eaba33e0dae5d721d2738740f29a), sans écriture sur disque. La lecture des trois fichiers de référence Hermes a été redirigée vers leurs octets vérifiés en mémoire ; ni la fonction de citation ni sa décision n’ont été remplacées. Aucun appel de modèle, d’appareil ou de service externe. Les observations de bail et d’autorité sont des doubles explicites et la copie SQLite utilise une table de test, pas un Store en production.

Vérification complémentaire dans le même environnement : la fonction `review_inputs` du [module M04](https://github.com/fahimahmedb/JARVIS/blob/d6364ae4ad86954996f2dd42e1f455168338fcc0/jarvis/m04_mission.py) a consommé [le paquet et les trois flux archivés](https://github.com/fahimahmedb/JARVIS/tree/a980fc0b2d982abbfb48cc381da2079454166790/evidence/dot/m04-provenance-continuation-20261217), puis la revue M06 a recalculé [les trois empreintes de citation historiques](https://github.com/fahimahmedb/JARVIS/blob/d38739fcc950c0604b64bf10b188e20befe0d46c/evidence/dot/m06-assurance-continuation-20261217/profiled-citation-proof.json), chacune liée désormais à la tentative de test. L’identifiant de test est constitué de 64 caractères `4` ; il ne désigne pas un bail réel. Cette vérification n’exécute pas la production de ce paquet par M04. Le module M04 n’est pas recopié sur cette branche.

**Prochaine preuve utile :** que le contrôleur M03 appelle les deux services sous son bail unique, conserve l’ancrage indépendamment de la copie et refuse tout crédit si l’avis manque, ne correspond plus ou ne couvre pas le chemin requis. Aucun gain R09, effet réel, restauration en service ou validation de vérité métier n’en découle.
