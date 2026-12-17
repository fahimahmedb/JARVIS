# M06 — diagnostic d’une copie fermée de la remise documentaire

Quelqu’un peut maintenant consulter une copie isolée de la petite base
[M03 remise hors ligne](https://github.com/fahimahmedb/JARVIS/tree/5f1c2e2c4a89887f8044738a18e732875d4968d8)
sans ouvrir le contrôleur, reprendre une demande, rouvrir les documents, ni
attendre un second registre de preuves.

~~~sh
python3 -B -S -m dev.m06.delivery_snapshot \
  --snapshot /chemin/de/la/copie.sqlite \
  --request-id IDENTIFIANT --expected-plan-sha256 EMPREINTE_DU_PLAN
~~~

Utiliser une **copie fermée et quiescente**, pas la base du service ; un fichier
WAL/SHM/journal à côté de la copie est refusé. Python doit exposer
sqlite3.Connection.deserialize (Python 3.11+ avec support SQLite). Le
diagnostic borne la copie à 4 Mio, la lit sans écrire, la désérialise en
mémoire et n’affiche aucun extrait de document. Ce plafond n’est pas une
politique de sauvegarde ou de rétention.

- **HISTORICAL_DELIVERY_LOCALLY_CONSISTENT** : reçu de la bonne demande et
  du plan demandé, identités et empreintes internes cohérentes. Le reçu
  reste historique. Si l’empreinte de remise a été conservée de manière
  indépendante, on peut la vérifier avec `--expected-delivery-sha256`,
  mais elle ne bloque pas la consultation diagnostique.
- **REQUEST_RECORDED_WITHOUT_DELIVERY** : le fichier montre un état enregistré
  sans reçu livré ; il ne dit pas si un processus tourne encore.
- **NO_REQUEST_IN_SNAPSHOT** : rien pour cet identifiant dans cette copie,
  pas une preuve d’absence dans le service.
- **UNVERIFIED_SNAPSHOT** (code 2) : copie ou reçu non cohérent avec la demande.
  Aucun statut exploitable n’est émis.

Le STOP rapporté est celui enregistré **dans la copie**. Il n’autorise
jamais à conclure sur le STOP actuel, le redémarrage, la fraîcheur, les droits
ou la qualification. Ne pas remplacer `readback` du service par ce diagnostic.
L’empreinte de la copie identifie ses octets, pas l’auteur ni le runtime.

## Recette M06

Quatre tests passés contre le vrai code M03 au pin ci-dessus, sur local
synthétique : sauvegarde SQLite d’un reçu et d’une lecture échouée, état STOP
figé alors que l’instance de test est repartie, empreintes et absence de
mutation vérifiées, ancien fichier auxiliaire refusé. Le résultat est encore
consultable sans épinglage externe du reçu ; si un pin est fourni, il doit
correspondre exactement. Les tests ne valident pas la restauration d’un
service natif, une file réelle ou une autorité de reprise.

Pour reproduire, joindre les deux modules M06 de ce dossier au même
arbre de travail DEV déjà épinglé, puis :

~~~sh
python3 -B -S -m unittest -v dev.m06.test_delivery_snapshot
~~~
