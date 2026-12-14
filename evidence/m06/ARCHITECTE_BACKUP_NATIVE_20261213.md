# ARCHITECTE M06 — admissibilité F24 du backup natif, 2026-12-13

Reprise OWNER 01h47 Paris, Sentinel_e9f1533f9ad481918e923618432ef318 (identifiant relayé, non introspecté), puis ordre de continuation. Périmètre M06 préparation indépendante, aucune opération sur un projet réel, aucun déploiement, accès/permission nouveau, changement de protection ou coût engagé.

## Identités et réconciliation

- Main 2c93a0fdd1deb1119b850cd71a34e8e1aa8daa8f ; ETAT 6a556a26c858b91a1c2dc7d8d8faa8111367cff6 ; MANDAT 37469364e8facdc24522be4dfac351eefff8d8df ; AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce ; ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682 ; rôle architecte b55dfa2457d5b29cd278890ec7280cf5b543702a. Reprise, autonomie, sécurité, preuves, zéro coût relus. get_repo privé ID 1493880881, permissions pull/push/admin déclarées vraies ; branche M06 réservée, aucune protection serveur inférée.
- Dernier reçu M06 au HEAD 6c5b97c9e8434806a2edfd5d58dbbc15c624a326, blob a471d10f13eefd181cdd76a9a72ee6a01bdde883, intact. Compare main 13b6095d...2c93a0fd : un seul nouveau reçu M02, COORD_M02_PM_OFFLINE_QUALIFICATION_20261213.md blob 39ae2c1e633c0a538c28512085437c364131ce62. PID 810366 exit 0 et PASS_SCOPE_M02_NATIVE_TOOL_STORE / PASS_SCOPE_M02_PM_MANAGER_OFFLINE_EXACT_FOUR rapportés avec logs par Coordinateur ; pas de rejeu, pas de nouveau test auteur de ces sujets. BLOCK_PM_STORE_INTEGRATION_NOT_DEMONSTRATED levé dans cette enveloppe précise ; BLOCK_REAL_M02 maintenu, pas de selected.json ni application/worker/modèle admis.
- M03 HEAD 8881db5ae645867b43dd3fd8986aaa61de90974f, ADR blob 3bbc29898256b5aab6f359ff14ee8df72b820564 : contraintes H01-H06 de réveil/canari conservées, pas de changement M06 nécessaire. M04 ba77225d337a1b651919c62910014a9eb8bebc1b inchangé. M05 53e4f7b35d92ca927c2bd634fc9cd463c3033a7f, contrat blob 7c6c41a8f48fb16fb9eb66b6ac47dd93b16fbf1f : refus génération absente et lecture sans auto-bootstrap, déjà couvert dans dernier delta M06. NO_CHANGE_REQUIRED pour ces raccordements ; aucun autre jalon repris.

## Source primaire et décision
NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64, hermes_cli/backup.py blob 9a811b99d1112bf755cf1d6f16703408d71fe499 lu directement sans import ni exécution. L179–188 et L311–357 : full backup inclut potentiellement secrets/vault ; L238–269/L480–499/L552–567 : external provider et archive ZIP non preuve de chiffrement ; L1003–1020/L1225–1377 : quick snapshot peut omettre pièces jointes, fichiers absents/volumineux ou copies échouées et publier un ID ; L761–823/L969–990 : import peut créer wrappers et démarrer gateway ; HOME non standard seul insuffisant. L1422–1441/L1476–1511 : quick restore réécrit cible, alias auth de confiance hors profil. L360–366/L401–440/L1236–1297 : capture DB par DB, pas de garantie démontrée d'un instant cohérent inter-bases. Déductions statiques, non incidents observés. Décision : REUSE des primitives natives sous admission, BLOCK pour invocation complète tant que frontières/absence d'effet/ensemble requis non démontrés ; aucun nouveau moteur de backup.

## Témoin synthétique réellement exécuté (hors produit)
Commande locale container Python -I -B -c avec le code suivant, uniquement fichiers temporaires créés par ce test, aucun réseau, aucun dépôt ou runtime projet, aucune commande Oracle. Python sqlite3 3.46.1 ; exit 0. Le témoin fixe un invariant artificiel d'égalité d'epoch pour deux bases ; il ne propose pas un protocole de production.

```python
import sqlite3, tempfile, pathlib, json
with tempfile.TemporaryDirectory(prefix='m06-synthetic-') as td:
    p=pathlib.Path(td)
    a=sqlite3.connect(p/'a.db'); b=sqlite3.connect(p/'b.db')
    for db in (a,b):
        db.execute('create table state (epoch integer not null)')
        db.execute('insert into state values (1)'); db.commit()
    def snapshot(src,name):
        with sqlite3.connect(p/name) as dst: src.backup(dst)
    def inspect(name):
        with sqlite3.connect(p/name) as db:
            return [db.execute('pragma integrity_check').fetchone()[0],
                    db.execute('select epoch from state').fetchone()[0]]
    snapshot(a,'a-early.db')
    for db in (a,b): db.execute('update state set epoch=2'); db.commit()
    snapshot(b,'b-late.db'); snapshot(a,'a-stable.db'); snapshot(b,'b-stable.db')
    mixed=[inspect('a-early.db'),inspect('b-late.db')]
    stable=[inspect('a-stable.db'),inspect('b-stable.db')]
    assert mixed==[['ok',1],['ok',2]] and stable==[['ok',2],['ok',2]]
    print(json.dumps({'sqlite_version':sqlite3.sqlite_version,'mixed':mixed,'stable':stable,
      'individual_integrity_pass':all(x[0]=='ok' for x in mixed),
      'mixed_epoch_rejected':mixed[0][1]!=mixed[1][1],
      'stable_epoch_accepted':stable[0][1]==stable[1][1]}));a.close();b.close()
assert not p.exists();print('TEMP_FIXTURE_REMOVED')
```

Sortie directe :
```text
{"sqlite_version": "3.46.1", "mixed": [["ok", 1], ["ok", 2]], "stable": [["ok", 2], ["ok", 2]], "individual_integrity_pass": true, "mixed_epoch_rejected": true, "stable_epoch_accepted": true}
TEMP_FIXTURE_REMOVED
```

Contre-exemple + témoin positif : deux copies SQLite individuellement intègres ne garantissent pas la cohérence inter-bases. Ce test prouve seulement le contre-exemple et l'oracle local ; zéro test du produit Hermes/JARVIS, aucune qualification F24/R1 ni prétention de sécurité runtime.

## Livraison et suite
RECETTE.md commit d1df45755d78821cee72da745934f6596e801023, blob cc54b770a72f7cd88b7bd00d74e0c5e058a843a3 ; ancien c4c471af0591922c70a759b9e7cbe432479272ae. Contrôles auteur : HEAD et blob relus avant écriture ; insertion réversible exacte, 23/23 T01–T16/R1–R7 identifiants préservés, cinq gardes textuelles, aucun espace terminal delta. Relecture distante et compare après publication : +12/-0, seul RECETTE.md, HEAD confirmé. Aucun autre artefact modifié hors reçu ; pas de changement critères, architecture globale, mandat ou ETAT. Revue indépendante UNKNOWN.

Prochaine action M06 : dès environnement exact admis, qualifier uniquement la voie de sauvegarde/restauration admissible sur fixtures A/B, oracle de cohérence et inventaire de preuves complet, refus secrets/effets/chemins externes avant toute mutation ; puis tests de produit et endurance selon contrat existant. Ne pas rejouer le témoin local sans modification matérielle. M02 sélection, M03 runtime, M04 réel et M05 F20 non qualifiés ; coût global UNKNOWN, endurance 0/3. PREPARATION_DOCUMENTAIRE_LIVREE / M06_RUNTIME_BLOCK / REVIEW_INDEPENDANTE_UNKNOWN. Aucun accès à Oracle/Quant ni autre projet ; STOP à la frontière technique, aucun autre lot indépendant à valeur matérielle identifié. Aucun travail asynchrone.
