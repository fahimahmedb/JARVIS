# R09 — challenge du constructeur JOIN sur clé primaire NULL

**Disposition :** PASS_SCOPE_R09_JOIN_NULL_PRIMARY_KEY_CHALLENGE / FINDING_CURRENT_JOIN_SKIPS_NULL_TASK_ID / PASS_SCOPE_SENTINEL_CORRECTION / PARK_M03_CONSTRUCTOR_JOIN_ADOPTION_PENDING_OWNER_REVIEW.

## Périmètre et autorité

Lot R09 evidence-only, indépendant du benchmark de performance et des 12 challenges déjà consignés pour le candidat JOIN. Il vérifie une équivalence sémantique du constructeur M03 ; il ne constitue ni une modification de code produit, ni un test de package, ni une admission, ni une qualification runtime. R09 ne modifie pas le code M03 ni ETAT.md.

Aucun accès Oracle, Quant-Trade, modèle, service, réseau, projet réel, credential, jeton ou base partagée. Aucun changement de schéma, index, permission, STOP, coût, activation ou intégration.

## Identités exactes relues

- main au début du lot : 23c222c0f35469c5dc1853d95865d6403aeaaad7 ; ETAT.md blob 2afbb5b463d91fa7fdb0546790891c7b36bc1294.
- Rôle R09 : roles/r09-performance-systeme.md blob bb8e81d935304495ef76dc14297d2fe34375e3c7.
- Source M03 : jarvis/core.py blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- Candidat étudié : branche support/r09-m03-provenance-batch-20261216 au HEAD communiqué 7d36366567f1128068a9e6cefb181bf129e8d34a ; fichier constructor-join.py blob b26f4456b904b5b249bda7d2eb5d4aed7572ba15. Le fichier local du sujet a été re-haché : Git blob SHA-1 identique.

## Contrat source et finding

Le DDL exact de core.py déclare tasks.id TEXT PRIMARY KEY sans NOT NULL. La colonne events.task_id est également nullable. Sur SQLite 3.46.1, une ligne tasks avec id=NULL est donc insérable et PRAGMA integrity_check retourne ok ; PRAGMA foreign_key_check ne signale pas de violation dans les fixtures testées.

Le constructeur actuel parcourt SELECT id FROM tasks et appelle Store.provenance(row["id"]). Pour task_id=None, la requête WHERE task_id=? ne matche pas SQL NULL et provenance() lève ADMISSION_EVENT_INVARIANT_FAILURE (aucun événement correspondant).

Le candidat JOIN initialise current = None puis ne finalise le dernier groupe que si current is not None. Une tâche à identifiant NULL n'est donc jamais finalisée ; elle est silencieusement omise et le candidat retourne PASS. C'est une régression fail-open par rapport au constructeur source.

Limite d'interprétation : Store.submit() fabrique un identifiant déterministe à partir d'entrées validées ; ce test ne démontre pas qu'une soumission normale produit un ID NULL. Il démontre que le schéma SQLite l'autorise et que le constructeur existant le refuse, alors que le candidat JOIN l'accepte. Le cas concerne donc un état persisté invalide ou créé hors du chemin normal, pas un bypass réseau ni une vulnérabilité d'accès observée.

## Test réellement exécuté

Commande : python3 -I -B challenge.py

Environnement : CPython 3.13.5, SQLite 3.46.1, Linux x86_64. Le script utilise le DDL pertinent copié du blob source exact, la boucle Store.__init__/Store.provenance source-derived, le candidat JOIN exact (blob épinglé), puis une correction candidate minimale avec sentinelle unset=object().

| Cas | Constructeur source | JOIN actuel | JOIN avec sentinelle | Intégrité SQLite |
|---|---|---|---|---|
| Tâche valide | PASS | PASS | PASS | ok |
| Une tâche id=NULL | Refusal | PASS (incorrect) | Refusal | ok |
| Tâche id=NULL + événement task_id=NULL | Refusal | PASS (incorrect) | Refusal | ok |
| Tâche valide + tâche id=NULL | Refusal | PASS (incorrect) | Refusal | ok |
| Deux tâches id=NULL | Refusal | PASS (incorrect) | Refusal | ok |
| Table tasks vide | PASS | PASS | PASS | ok |

**Résultat : 6/6 scénarios attendus.** Zéro violation FK dans les six fixtures. Le candidat courant accepte les quatre formes avec ID NULL ; la correction restaure exactement le refus du constructeur source dans ces cas et préserve le nominal ainsi que la table vide.

## Correction minimale proposée — non intégrée

Dans candidate_fixed.py, remplacer le sentinelle implicite None par un objet distinct :

~~~python
unset = object()
current = unset
...
if current is not unset and task_id != current:
    finish(count, raw)
...
if current is not unset:
    finish(count, raw)
~~~

Cette correction ne modifie ni SQL, ni schéma, ni politique ; elle force le groupe NULL à passer par finish(0, None), qui lève le même refus que le constructeur source. Le fichier reste une proposition DEV-only pour revue par M03.

## Décision et prochaine action

- **Finding confirmé :** le candidat constructor-join.py actuel n'est pas sémantiquement équivalent au constructeur source sur les lignes tasks.id=NULL admises par le schéma.
- **Correction ciblée :** la sentinelle distincte rétablit le refus dans le test source-slice.
- **Adoption : PARK.** M03 reste propriétaire de core.py et doit examiner la correction, puis décider de l'intégrer ou non sur sa propre branche et exécuter sa suite maintenue. R09 ne modifie pas le code consommateur.
- Le candidat mapping batch reste PARK pour le constructeur en raison de son allocation Python croissante ; le candidat Workspace.status demeure un sujet distinct. Aucun gain de mission complète n'est revendiqué.

## Limites explicites

Le package complet, les tests maintenus M03, le runtime, une base réelle, une concurrence de writers, Oracle, Quant et une mission complète n'ont pas été exécutés. Aucun état de production n'est inféré. La correction candidate n'est pas intégrée et n'a pas reçu de revue indépendante. L'activité de l'ancien fil R09 reste UNKNOWN ; ce reçu ne revendique pas sa quiescence.
