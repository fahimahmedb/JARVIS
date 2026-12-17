# M06 — retrouver une recherche sans résultat dans une copie fermée

Une recherche historique peut n’avoir trouvé aucune occurrence, sans que
la mission soit terminée. Ce diagnostic lit la petite base fermée, puis
distingue ce cas d’une demande manquante ou sans résultat. Il n’ouvre pas
le service, ne relit pas les documents et n’active ni reprise ni autorité.

~~~sh
python3 -B -S -m dev.m06.native_absence_backup \
  --snapshot /chemin/de/la/copie.sqlite \
  --project PROJET --task-id ID_CONNU
~~~

Utiliser une **copie fermée et quiescente**, pas la base active. Les copies
avec fichiers WAL/SHM/journal à côté, liens symboliques, taille supérieure
à 4 Mio ou qui changent pendant la lecture sont refusées. Python doit
exposer SQLite `Connection.deserialize`. La limite est celle du diagnostic,
pas du service : les octets sont relus en mémoire et ne sont pas modifiés.

- **HISTORICAL_ABSENCE_LOCALLY_CONSISTENT_UNATTESTED** : ligne de tâche,
  événements dans leur ordre, origine et empreinte du rapport concordent
  dans la copie ; zéro correspondance parmi les seules requêtes couvertes.
  Le format M03 récent lie aussi explicitement origine et réservation.
- **NO_CLASSIFIABLE_NEGATIVE_OBSERVATION** : la demande n’a pas un tel
  résultat dans cette copie. Ne pas l’afficher comme « zéro occurrence ».
- **TASK_NOT_IN_COPY** : aucune ligne ne correspond à la demande dans ce
  projet de cette copie.
- **UNVERIFIED_NATIVE_ABSENCE_COPY** (code 2) : données hors contrat ; aucun
  résultat historique n’est affiché.

L’option `--expected-report-sha256` est **facultative** : elle vérifie une
empreinte détenue séparément si elle existe. L’absence d’un registre externe
n’empêche pas le diagnostic local. Aucun de ces états ne prouve la provenance
de la sauvegarde, la fraîcheur, le STOP actuel ni une conclusion métier.
Le STOP rapporté est celui **enregistré dans la copie**.

Le code est séparé de la voie native M03. Il ne faut pas utiliser son résultat
pour remplacer les contrôles d’admission, de libération, de STOP ou du canal
privé. Le résultat ne transmet ni extraits, chemins de documents, ni termes.

## Recette M06

Sur les candidats synthétiques M03
[4afc129](https://github.com/fahimahmedb/JARVIS/tree/4afc12933239f31c345d106acaffaaf6dceec47b) (format initial)
et [dc04f31](https://github.com/fahimahmedb/JARVIS/tree/dc04f315693314ac622bfbeaa55f5cfb65731a20) (origine/réservation),
les nouveaux tests vérifient :
- la distinction entre « terme absent », accent/casse différents,
  correspondance à la coupe UTF-8 d’une page et pièce non interrogée ;
- le refus d’une empreinte rattachée à l’autre demande dans deux Stores
  ayant le même identifiant de tâche et la même génération ;
- la consultation historique d’une copie sans registre externe, sans
  modification d’octet, et le faux zéro refusé sur une demande en attente.

Dans l’arbre de travail DEV déjà épinglé, joindre les fichiers de ce dossier
et le lecteur `delivery_snapshot.py`, puis :

~~~sh
python3 -B -S -m unittest -v tests.test_m03_covered_absence \
  dev.m06.test_native_absence_scope dev.m06.test_native_absence_backup
~~~

Aucun document réel, modèle, Oracle, service continu ni canal privé utilisé.

## Contrôle de rendu séparé

Sur le [reçu M03 fictif](https://github.com/fahimahmedb/JARVIS/blob/dc04f315693314ac622bfbeaa55f5cfb65731a20/dev/m03/evidence/literal-absence.synthetic.json)
et la [vue M05 épinglée](https://github.com/fahimahmedb/JARVIS/tree/dbd512c815b8bca25218416ad927241349f66d96),
deux tests passent : HTML historique produit à l’identique, puis un signal du Store
fictif réellement arrêté masque le détail, même avec l’ancien reçu encore présent
dans les entrées. Aucun test de navigateur ou d’appareil n’est revendiqué.
Le test utilise les modules M05 `render_m03_literal_absence.py` et
`render_m03_delivery.py`, le JSON d’entrée ci-dessus comme
`reference-negative-receipt.json` et le HTML du pin M05 comme
`reference-negative-preview.html` dans le même arbre temporaire.

~~~sh
python3 -B -S -m unittest -v dev.m06.test_native_absence_renderer
~~~
