# M03 · Cinq demandes de service dans un seul passage autonome DEV

**Résultat observé : quatre demandes locales consommées, une suspendue, zéro reprise aveugle.** Le [premier raccord](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/RECEIPT.md) répond à une demande. Cette extension l’enchaîne sur **trois projets synthétiques** à partir d’un seul appel à `FixtureBatch.advance()`. Elle n’installe ni minuterie ni runtime et ne prétend pas faire fonctionner JARVIS en permanence.

Depuis la racine de cette branche DEV, avec Git et Python standard :

```sh
python3 -S -B -m tools.m03_autonomy_dev
PYTHONPATH="$PWD/tests:$PWD" python3 -S -B -m unittest -v test_document_batch_fixture
```

La commande ne lit pas de projet de l’Owner. Elle fabrique et nettoie sa propre base SQLite, ses trois dépôts Git et dix documents de test. Chaque appel du pilote crée une **nouvelle fixture**, pas une reprise d’un passage antérieur.

## Ce que montre le [résultat brut](terminal.json)

| Tour | Projet | Priorité | Dernier tour avant sélection | Consommation locale |
|---:|---|---:|---:|---|
| 1 | analysis | 90 | 0 | deux citations, une condition atteinte, une sous le seuil |
| 2 | integration | 50 | 0 | revue M06 non concluante pour l’annexe : BLOCK, aucun reçu terminal ni vue |
| 3 | operations | 20 | 0 | deux citations, une condition atteinte, une sous le seuil |
| 4 | analysis | 80 | 1 | deux citations, une condition atteinte, une sous le seuil |
| 5 | integration | 10 | 2 | nouveau dossier indépendant consommé ; le dossier du tour 2 reste bloqué |

Le tour 3 devance la priorité 80 : le superviseur sert d’abord un projet qui n’a pas encore été servi. La priorité départage ensuite les dossiers du même rang. Le [pilote](../../../tools/m03_autonomy_dev.py) ne fournit pas cet ordre au [coordinateur](../../../jarvis/document_batch_fixture.py) : celui-ci appelle le planificateur existant `Supervisor.admit_next`, puis `Supervisor.cycle` avec la demande correspondante, sans second claim. Aucun autre ordonnanceur.

La condition de chaque dossier est la présence littérale d’un terme dans deux contenus distincts. Dans les quatre dossiers lisibles, un terme satisfait cette condition, l’autre non. L’annexe du tour 2 ne fournit **aucune citation exploitable**. Une seule anomalie est injectée ; le [contrôle](../../../tests/test_document_batch_fixture.py) où cette annexe redevient exploitable rend 5/5 reçus. Le défaut d’un dossier ne condamne pas les dossiers de chemins disjoints. Un chevauchement de chemins dans le même projet est refusé avant admission. Cela ne démontre ni l’indépendance causale des tâches réelles, ni l’indépendance de deux contenus.

**Comptage :** 5 baux, 4 avis conservés, 4 reçus de contrôle local, 4 archives relues après réouverture, 0 tâche rejouée au second appel dans le même processus, 33 événements au total. Le coordinateur consomme les deux HTML et la comparaison JSON de chaque réussite, compare leurs empreintes au reçu et ne transporte ni extrait ni page dans le projet suivant. Il ne rend que des compteurs et métadonnées. `NO_REMAINING_FIXTURE_ORDER` signifie « aucun ordre neuf », pas « tous les objectifs réussis ».

## Arrêt, reprise et preuve

- [Essai en échec avant correction](RED.log) : retirer une autorisation entre deux groupes empêchait le claim, mais le planificateur avait déjà ajouté une ligne PENDING. La variante finale vérifie aussi les demandes éligibles **avant** l’admission. Cette vérification conservatrice arrête le passage si une autorisation n’est plus disponible. Elle ne constitue pas un verrou distribué.
- [19 tests ciblés](GREEN.log) : commande complète, arbitrage et équité, dossiers disjoints, arrêt global et par projet, arrêt survenu pendant la revue, perte de confirmation après commit, révocation, dérive de révision, disparition d’un avis et affichage altéré. Les 267 tests du candidat précédent ne sont pas recomptés ici. Ses 63 fichiers épinglés restent identiques ; [banc étendu à 66 fichiers](pins.json), Python 3.12.16, SQLite 3.55.0, Git 2.56.1, Linux x86_64.
- Une pause explicite peut se poursuivre **dans le même processus**. Aucun STOP n’est réarmé par le lot. Un STOP pendant une admission peut laisser une ligne non louée : isoler le lot, jamais de repli sur le worker générique. Une revue interrompue garde son état inconnu. Une perte de confirmation, un changement de file inexpliqué ou un reçu incohérent imposent une réconciliation indépendante, sans deuxième bail. Une copie rouverte ne fournit pas une nouvelle autorité d’exécution.
- Retour arrière : ne pas adopter les trois nouveaux fichiers. Les objets du raccord de départ sont inchangés. Le seul succès `DONE_VERIFIED` est le contrôle d’une donnée synthétique, jamais la qualification d’une mission propriétaire.

**Seuil réel inchangé :** autoriser et authentifier les ordres et leurs versions hors de la fixture ; réconcilier la lignée et les effets avant reprise hors processus ; vérifier le lecteur, l’isolement et la capacité effective du runtime admis. Aucun Oracle, service partagé, inférence, modèle supplémentaire, coût ou élargissement de droit. Qualification de boucle M01/M02 séparée, C2 STOP et autres gates conservés.
