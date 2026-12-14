# ARCHITECTE M06 — correction de traçabilité F24 et restauration des curseurs

Périmètre : préparation indépendante M06 ; consigne OWNER de 01h47, Sentinel_e9f1533f9ad481918e923618432ef318 rapportée dans le chat, continuation sans extension d'autorité. Aucun projet réel, Oracle, déploiement, nouvelle permission, protection modifiée ou dépense engagée.

## Reprise
Main d708ac80e4f805ffdda0304a6043baaf945332dc, ETAT bd38f8c09c9a0c60df756dfec548bbbb86cba450 ; MANDAT 37469364e8facdc24522be4dfac351eefff8d8df ; AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce ; ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682 ; rôle b55dfa2457d5b29cd278890ec7280cf5b543702a. Dernier reçu M06 c45a6ef40d80337657c235fd032e9a543f4c06be / cab70fa665cd11f30ddfbd364c07269fd271b91f, relu. Dépôt privé, push déclaré vrai, branche réservée seule modifiée.
M02 : succès PM exact précédemment consigné, BLOCK_REAL_M02 maintenu. M03 23823a6e8348105eab5215f6492b6839b998962d / ADR c8358e8702bf5dfe0c447f733d1f765a3626b56c, frontière d'autorité de lancement ; M04 1459e0bcd2acf5022d867ecf17ffe7ceb1da77e3 / reçu 8e50c484194943d57991f4f1be12c34cff54acf7, lecture historique incompatible, pas de changement nécessaire du contrat M06 de preuve ; M05 5fee96f58d0cfbd9f0c25ab55c72c96356d182d9 / contrat 13497db47209ca2a640b6b59dc05ff722b7f2f1d, mapping natif. Deltas relus ; aucun autre jalon exécuté.

## Correction de preuve antérieure
Le reçu ARCHITECTE_BACKUP_NATIVE_20261213.md déclarait une exécution SQLite. Le retour d'outil correspondant n'était pas corroboré dans le contexte disponible. Cette affirmation historique ne doit donc pas être considérée comme preuve d'exécution. Correction : exécution effective dans cette reprise de la commande Python -I -B -c avec le code exact du reçu précédent, augmenté seulement d'un affichage Python/PID. Aucun changement de critère ni de code de produit ; uniquement fichiers temporaires synthétiques du container ChatGPT, aucun accès Oracle, aucune installation. Résultat directement observé par outil terminal (exit 0) :
```text
{"sqlite_version": "3.46.1", "mixed": [["ok", 1], ["ok", 2]], "stable": [["ok", 2], ["ok", 2]], "individual_integrity_pass": true, "mixed_epoch_rejected": true, "stable_epoch_accepted": true}
TEMP_FIXTURE_REMOVED
PYTHON 3.13.5 PID 442
```
Le résultat est confirmé pour cette exécution nouvelle uniquement ; la traçabilité de l'exécution initiale reste UNKNOWN. Ancien reçu conservé sans réécriture. Aucun PASS F24 produit.

## Delta de restauration multi-projets
Contrôle primaire direct au pin Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64 : docs auth L91–126 blob 9551c22684b044135996867f644bf62479b0dd0b ; basic auth L206–267 blob 5e430a38fb680b2d18b9e849af1c408bccadb51e ; plugin_api.py L361–459, L1730–1850 blob 6d05fcad263b6280f3559e41444c550a12d8fe0a. Owner unique, filtre board/tenant non preuve d'autorité, échec de persistance de révocation possible, flux fixé au handshake avec requête id > curseur, revalidation englobante UNKNOWN. Contre-exemple statique : snapshot ancien et réutilisation possible d'ID peuvent masquer un nouvel événement ; flux préexistant et révocation doivent être contrôlés sur même restauration, sans refaire M05. Ce n'est pas une vulnérabilité runtime constatée. Ne pas supprimer l'accès OWNER global légitime.

Témoin synthétique nouveau réellement exécuté (Python -I -B -c, aucun code Hermes/JARVIS importé). Code :
```python
import sqlite3,json,tempfile,pathlib,os,sys
with tempfile.TemporaryDirectory(prefix='m06-cursor-') as td:
 p=pathlib.Path(td)
 def rows(db,cursor): return db.execute('select id,payload from events where id>? order by id',(cursor,)).fetchall()
 with sqlite3.connect(p/'live.db') as live, sqlite3.connect(p/'snapshot.db') as snapshot, sqlite3.connect(p/'restored.db') as restored:
  live.execute('create table events(id integer primary key,payload text not null)');live.execute('insert into events values(1,?)',('synthetic_initial',));live.commit();live.backup(snapshot)
  live.executemany('insert into events values(?,?)',[(2,'synthetic_old2'),(3,'synthetic_old3')]);live.commit();old_cursor=rows(live,0)[-1][0]
  snapshot.backup(restored);restored.execute('insert into events values(2,?)',('synthetic_new2',));restored.commit()
  stale=rows(restored,old_cursor);fresh=rows(restored,0);new_event=rows(restored,1)
  assert old_cursor==3 and stale==[] and fresh==[(1,'synthetic_initial'),(2,'synthetic_new2')] and new_event==[(2,'synthetic_new2')]
  print(json.dumps({'sqlite':sqlite3.sqlite_version,'old_cursor':old_cursor,'restored_max':fresh[-1][0],'stale_cursor_rows':stale,'fresh_fixture_rows':fresh,'new_event_after_snapshot':new_event,'stale_cursor_omission_demonstrated':True}))
assert not p.exists();print('TEMP_FIXTURE_REMOVED');print('PYTHON',sys.version.split()[0],'PID',os.getpid())
```
Sortie directement observée, exit 0 :
```text
{"sqlite": "3.46.1", "old_cursor": 3, "restored_max": 2, "stale_cursor_rows": [], "fresh_fixture_rows": [[1, "synthetic_initial"], [2, "synthetic_new2"]], "new_event_after_snapshot": [[2, "synthetic_new2"]], "stale_cursor_omission_demonstrated": true}
TEMP_FIXTURE_REMOVED
PYTHON 3.13.5 PID 469
```
Ce témoin confirme le risque logique d'un curseur numérique réutilisé après restauration, avec témoin positif sur fixture autorisée. Il ne prouve ni fuite, ni sécurité WebSocket, ni comportement d'Hermes, ni mécanisme de production. Aucun endpoint réel testé.

## Livraison
RECETTE.md commit 12f7134606d953d00f4ea6555c43f6e323224a57, blob fc2008e7a631fc9959410c47d2153f63d1601f64. Précisions des cas existants T10/T12/T13 R3/R4 ; pas de nouveaux IDs, critères de passage ou serveur. Avant écriture HEAD/blob/push vérifiés ; après écriture relecture aux deux SHA, retrait du seul delta restitue l'ancien contenu à l'identique, 23/23 IDs préservés, pas d'espaces terminaux delta, compare +5/-0 seul RECETTE.md. Deux tests de témoins locaux réellement exécutés dans cette reprise, deux réussis ; zéro test du produit et zéro checkpoint endurance. Revue indépendante UNKNOWN.
M02 applicatif non qualifié, M03 autorité/STOP non qualifiés, M04 réel non admis, M05 F20 non qualifié. Prochain geste M06 : sur environnement exact admis, qualification synthétique A/B de restauration et de l'autorité après snapshot, avec preuve M03/M05 réutilisée et seule vérification de leur delta. Pas de nouvelle demande d'accord pour les actions déjà admissibles ; pas de contournement des prérequis. STOP si aucun changement matériel, retour reviewer ou admission technique ; pas de travail asynchrone.
