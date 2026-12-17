# M02 · Réutiliser un avis D04 uniquement pour la bonne demande en attente

Ce composant relie une observation proposée par Astra à une demande **nouvelle**, distincte de celle qui a produit le rapport D04. Il ne consulte pas la file, n’ouvre pas de document, ne prend aucun bail et ne décide pas d’une admission. Le contrôleur M03 doit fournir la projection de la demande et le pin de son manifeste, puis refaire ses validations dans sa propre transaction. La recette de base teste une projection double ; le raccord complémentaire ci-dessous utilise la vraie projection M03 et deux bases SQLite.

## Résultat de la recette

Le [rapport DEV M03 épinglé](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/terminal.json), le [comparateur Astra épinglé](https://github.com/fahimahmedb/JARVIS/blob/44661d5efa3892cd41492a4eeab87c9da9242ea4/research/astra-intelligence/phase2/astra2/strategy.py) et les [offres M02](../../../fixtures/m02/d04-information-offers.json) donnent une seule option utile : vérifier `alpha` dans `brief.txt`, pour une unité sans toucher à la réserve. La copie déjà représentée n’ajoute rien. Ce lot n’a effectué **aucune** lecture supplémentaire ; voir l’observation historique séparée [PROCHAINE_OBSERVATION_D04_DEV](PROCHAINE_OBSERVATION_D04_DEV.md).

11 tests vérifient le positif sur les octets du vrai rapport synthétique et refusent les erreurs de projet, source, objectif, vieux dossier, STOP, reprise, budget, manifeste et option retouchée. Une génération différente n’interdit pas toute nouvelle analyse : elle invalide l’ancien conseil. Les résultats restent `authority_granted:false`, `execution_authorized:false` et `task_finish:NOT_EXECUTED`.

```sh
PYTHONPATH="$PWD" python3 -S -B tests/m02_d04_preclaim_consumer.py \
  terminal.json strategy.py fixtures/m02/d04-information-offers.json
```

Les deux fichiers externes à la branche doivent être des copies déjà obtenues des liens épinglés ci-dessus. Ce test n’emploie pas Oracle, Qwen, les sept pièces réelles ni un service déployé.

## Raccord M02–M03 réellement exercé

Le [harnais](../../../tools/m02_m03_preclaim_joint_dev.py) crée deux demandes distinctes dans un seul commit Git synthétique. Le premier Store exécute la demande D04 et en relit le reçu. Un **second Store dédié et neuf** réserve la nouvelle demande, conformément à la règle M03 qui interdit de convertir un ancien catalogue ordinaire. Le manifeste relie explicitement la nouvelle demande à l'ancien rapport épinglé, sans réutiliser son identité de tâche.

Le [résultat du raccord](https://github.com/fahimahmedb/JARVIS/blob/9c59acd17a77fcbf3dc9c7f89996ff99fa63e1bb/evidence/dot/m02-m03-preclaim-20261217/terminal.json) laisse la deuxième demande `PENDING_PRECLAIM`, sans tentative, avec une seule option : vérifier `alpha` dans `brief.txt` (2 unités mesurées de plan, 1 préservée pour la vérification). La préparation et l'avis ne réalisent pas cette observation. Après STOP puis RESUME, les 15 champs du conseiller redeviennent identiques ; seul le garde extérieur `same_controller_context` refuse l'ancien conseil. Le redémarrage du Store exige également une nouvelle analyse.

La recette complète associe la branche M02 et le moteur M03 à `d812bb8184f28cdb1092b17c6a28087d48955d6d`, avec leurs dépendances épinglées M04/M05/M06, localement. Appeler `python3 -B -m tools.m02_m03_preclaim_joint_dev strategy.py` dans ce checkout DEV composé. Ce n'est pas une fusion ni une activation de la file réelle.

## Observation réellement effectuée en DEV

Le même harnais dispose d'une option distincte `--execute-fixture`. Après avoir vérifié que STOP→RESUME invalide l’ancien avis, il recalcule le conseil et vérifie que l’unique choix est celui de l'ordre déjà réservé par le contrôleur. Dans un ordre synthétique groupé sur **le même fichier**, le terme `proof` sert uniquement de contrôle de citation positif déjà connu. Ce contrôle n’est pas une nouvelle réponse à la question sur `alpha`. La demande suivante produit une remise `DONE_VERIFIED` en **une tentative** ; son archive a été relue indépendamment du handle initial. M02 ramène la fourchette de contenus contenant `alpha` de 1–2 à **1**, sous le seuil de 2. C'est uniquement une absence littérale dans cette sélection, pas un jugement métier.

Le cas `alpha` seul avait été bloqué à M06 : une pièce ne contenant aucun terme demandé ne pouvait pas passer l'exigence actuelle de citation. Le cas mixte n'enlève pas cette exigence et ne corrige pas la restitution d'un résultat purement négatif. Deux unités d’observation locale (page, recherche groupée) et une réserve préservée ; aucun second fichier, modèle, document réel ni service Oracle. [Reçu du parcours consommé](https://github.com/fahimahmedb/JARVIS/blob/e8658b9bcb1c3c882c4f43f18e8f7f0f4d776f6b/evidence/dot/m02-m03-preclaim-20261217/terminal-consumption.json).

## Le cas sans aucun terme positif, raccordé ensuite

L'[intégration M03](https://github.com/fahimahmedb/JARVIS/blob/3356d5c24594f931d80975c20cc5d8abfac8802b/dev/m03/CONTROLLED-DELIVERY.md) vérifie séparément une observation entièrement négative. Le nouveau [consommateur M02](../../../tools/m02_d04_negative_addendum.py) accepte seulement **un fichier et un terme** dans un reçu négatif exact, épinglé par le contrôleur. Il exige les octets de la demande contrôleur indépendamment retenus, la même source/projet/version que le bilan antérieur, et une seconde tâche/tentative distincte. La réservation et l'origine du résultat négatif sont également comparées aux valeurs retenues par le contrôleur. Un reçu ancien ou un autre fichier ne réduit pas les bornes ; une absence déjà connue sur les mêmes octets ne compte pas deux fois.

Le harnais a maintenant le mode `--negative-only-fixture`. Il vérifie la même question `alpha` sans exiger la citation positive `proof` : 1–2 → **1, sous le seuil 2**, sans extrait, assertion métier, action supplémentaire ni reçu de succès. Le suivi local reste `BLOCK` avec une tentative et zéro reçu de réussite. Le mode mixte conserve `DONE_VERIFIED` en une tentative. [Résultats absents seuls et mixte](https://github.com/fahimahmedb/JARVIS/blob/b376c72c6d4ed63e85d637000cfd854dd3f8f71d/evidence/dot/m02-m03-preclaim-20261217/terminal-pure-negative.json), sur le moteur DEV exact `3356d5c`. Ni Qwen, ni Oracle, ni document réel et ni exposition d'une sortie privée.

## Deux questions au même coût sur la même pièce

Le mode `--negative-bundle-fixture` et le consommateur `narrow_grouped_absence` réutilisent un seul rapport d'absence complète pour deux à quatre termes **demandés exactement sur la même pièce**. Les termes restent repérés par leur position dans la demande épinglée et ne sont pas ajoutés après coup. Si une borne ne peut pas être justifiée (terme dupliqué, résultat groupé partiel, contradiction avec une présence déjà établie, autre tentative), la projection ne livre pas un mélange d'anciennes et de nouvelles conclusions.

Le banc DEV réel sur moteur `3356d5c` retient un seul contrôle documentaire, **2 unités d'observation comme dans le cas simple**, et protège la réserve d'une unité. Deux questions passent chacune de 1–2 contenus possibles à 1, sous le seuil 2. Un seul fichier et une seule tentative de suivi ; `BLOCK` avec zéro reçu réussi et sens métier inconnu. Le négatif simple et le mixte restent inchangés. [Reçu du groupe et de ses deux témoins](https://github.com/fahimahmedb/JARVIS/blob/9e70cbd382f469d0f7993e8b7c898d5d114bf4a7/evidence/dot/m02-m03-preclaim-20261217/terminal-grouped-absence.json).

## Ne plus revenir avec le même conseil

Après relecture du négatif indépendant, [`assess_followup`](../../../tools/m02_d04_post_absence.py) compare le dossier, la demande et les termes vérifiés à l'offre Astra épinglée. Quand toutes les questions de l'offre ont été couvertes, il répond `NO_RECHECK_NEEDED` au lieu de recommander encore la même lecture. Une preuve partielle ne ferme pas la question restante ; une preuve absente ou croisée reste inconnue ; STOP prime. Ce composant ne modifie pas le rapport d'origine et ne fait avancer aucun état de file.

Les cas simple et groupé ont chacun fourni un négatif unique sur le vrai Store DEV, puis l'ancien conseil a été écarté ; aucune deuxième tentative. Le cas mixte reste opérationnel sur le banc. [Reçu du test de non-répétition](https://github.com/fahimahmedb/JARVIS/blob/05f3d9bf93f8a44390d819afeaa008a602d6dcfa/evidence/dot/m02-m03-preclaim-20261217/terminal-no-repeat.json). 7 tests du composant, en plus des 15 tests de calcul.

### L’ancienne réponse n’empêche pas de relire une nouvelle version

Le consommateur `m02_d04_redecision.redecide` reconstruit les choix à partir
de l’export D04 courant, de ses contrôles frais et du même calcul Astra. Il
ne transfère pas un verdict entre exports, même si le chemin, le nom de la
question ou toutes les offres sont identiques. Une absence peut réduire les
options sur **la seule base désignée par le manifeste de réservation M03
épinglé indépendamment**. Ce manifeste lie l’ancienne tâche et son export à
la nouvelle tentative d’observation. Une question encore entière est
conservée. S’il en reste mais que rien n’est disponible dans le budget,
`PARK_UNRESOLVED_WITHOUT_USEFUL_OFFER` n’annonce ni clôture ni succès.

La commande groupée ci-dessus exécute aussi une deuxième révision Git de
la fixture et une base SQLite distincte. Sans modification, un ancien résultat
négatif validé supprime la relecture. Le nouveau fichier garde le même chemin
mais contient un des deux termes précédemment absents : l’ancien décompte ne
masque donc pas la nouvelle offre. La lecture depuis les octets exacts
fournis fait atteindre le seuil à ce terme, l’autre reste en dessous. Les
anciens contrôles sont refusés, STOP prime et la recommandation ne change
pas l’état de la file. Les SHA Git et d’attestation varient selon le rejeu ;
ces invariants sont testés. Aucun accès réseau, Qwen, Oracle, service en
production ni mission réelle.

Référence locale : `evidence/dot/m02-m03-preclaim-20261217/terminal-revised-subject.json`.
Huit tests exercés sur le nouveau consommateur, sept sur l’ancien.

### Choisir une première lecture et ne faire la seconde que si elle distingue encore deux résultats

`certify_current` applique l’algorithme d’information conditionnelle Astra
épinglé (blob Git `1427f314f6e9a252d89c5e34ab61c243d893ce49`, SHA-256
`ae172620163a03c34a8b0e979a9b34300d387cff8d3da4668c4f57ebd0e9cc31`) au
même état vérifié que `redecide`, pas au passé. L’empreinte de cette
réévaluation doit encore correspondre exactement. Le certificat compare
toutes les possibilités d’un terme littéral, sans probabilité présumée, puis
expose les premières lectures de coût minimal parmi celles qui conservent
la même garantie au pire. Une source inaccessible reste une inconnue.
Aucune activation, lecture automatique, transition de file ou conclusion métier.

Sur trois pièces fictives différentes (vraie fixture DEV Git/SQLite), le
moteur recommande d’abord la lecture qui coûte 2 unités ; si elle suffit,
la lecture à 3 unités est inutile. Dans la branche négative effectivement
observée, l’attestation relue après réouverture réduit les bornes de 1–3 à
1–2. La suite à 3 unités devient l’unique recommandation et conserve 1
unité de réserve. Avec ce même budget mais sans la preuve négative, rien
ne garantit qu’on pourra trancher. La seconde lecture n’a pas été exécutée.
La première, négative, ne crée aucun reçu de mission réussie.

Pour reproduire, utiliser le même assemblage M03 `3356d5c...` plus les
deux blobs Astra séparément épinglés, puis :
```sh
python -B -S -m tools.m02_d04_conditional_dev strategy.source information.source
```
[Reçu](../../../evidence/dot/m02-m03-preclaim-20261217/terminal-conditional.json).
21 tests unitaires (dont 6 pour le nouveau certificat), aucun modèle ou service réel.

#### Exécution contrôlée de la branche dont la preuve négative appelle une seconde lecture

Sans option, la CLI reste en mode conseil, où la seconde lecture n'est pas
exécutée. Avec `--execute-local-follow-up`, la recette autorise séparément
un second ordre **synthétique**, à condition qu'il corresponde au contenu et
au coût du seul choix restant. Le même Store reçoit deux tentatives
distinctes. La première lecture confirme l'absence et reste `BLOCK` ; la
seconde confirme la présence sur sa propre pièce et sa preuve est relue après
réouverture. Le décompte final est exactement 2, pour 5 unités mesurées
(2 + 3) et 1 de réserve intacte. Aucune répétition, aucune promotion de
l'ancien résultat en réussite, aucune mission réelle. 
[Reçu](../../../evidence/dot/m02-m03-preclaim-20261217/terminal-conditional-consumed.json).
