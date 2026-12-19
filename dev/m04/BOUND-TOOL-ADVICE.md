# Candidat DEV : deux décisions avec les mêmes compteurs, selon les pièces lues

**Résultat discriminant :** trois variantes fictives de taille L06 ont chacune **7 documents, 19 recherches, 696 062 octets, 3 termes trouvés, 3 lignes et 3 occurrences**. Le dossier nominal ne prouve aucun usage réel ; la copie du même journal ne change pas l’avis ; une contre-preuve distincte **impose l’abstention sur git.source** malgré les compteurs inchangés. [Sortie du banc exécuté](evidence/bound-tool-advice.synthetic.json).

## Frontières qui ne doivent pas être fusionnées

1. **Avant validation du résultat :** `verify_and_prepare` relit les objets Git admis via le lecteur M04 et recalcule le reçu littéral au même bail. Un candidat privé conserve la preuve d’observation, l’identité du bail et l’empreinte des mêmes compteurs. Le texte doit fournir des fiches de preuve strictes dans les pièces autorisées ; les compteurs seuls ou l’absence de preuves ne donnent aucun avis. Aucun contenu brut ou chemin n’est publié.
2. **Après lecture vérifiée du résultat admis :** `seal_after_readback` exige indépendamment le bail, l’empreinte attendue de l’observation, l’empreinte du candidat et le reçu authentifié de la même tâche. Les compteurs doivent être exactement identiques à ceux recalculés. L’ancien reçu, le candidat re-haché seul ou les champs d’identité de la réponse publique ne suffisent pas. Pas de nouvelle lecture ni de modification de la file à cette étape.
3. **Remise :** `project_for_recipient` réclame le reçu et ces pins détenus côté serveur ainsi qu’un garde actuel. Le résultat visible ne contient que les outils, stades, états, alias/LF de preuve et l’action. STOP ou identité inadmissible ne donnent aucun avis. Ce garde dans un banc local ne garantit pas une publication réelle atomique.

M03 conserve le format signé de comptage. Le consommateur éventuel doit faire vérifier puis conserver séparément, dans sa frontière admise, le lien candidat→observation→bail→remise ; cette preuve n’est pas actuellement transmise par la route de comptage. Ce banc consomme le **vrai Git local et le vrai vérificateur de lecteur**, mais utilise une **remise M03 extérieure simulée**. Il n’est ni le reçu signé de la file, ni un verdict de déploiement, ni une lecture du corpus réel. Il ne certifie pas Astra.

**Tests exécutés : 6/6 pour le nouveau contrat.** 28/28 avec la régression des lecteurs, la PR128 (dont `a5ca75ac`) et l’avis historique. Le banc couvre la contradiction/duplication, le remplacement du compte ou du reçu, le refus après STOP et la tentative étrangère. Prochains consommateurs : M03 pour savoir s’il peut fournir le contexte privé, M05 pour la projection, M06 pour la vérification indépendante.

```sh
python3 -B -m unittest -v dev.m04.test_bound_tool_advice
python3 -B -m dev.m04.demo_bound_tool_advice
```

## Suite V2 : consommation sans une troisième lecture et citation limitée

- `prepare_with_summary(...)` rend **le même** objet littéral déjà vérifié, plus le candidat privé distinct. Un test instrumenté compte exactement sept lectures pendant cette vérification ; il n’y a pas une seconde passe de vérification. La passe de lecture initiale du worker reste distincte.
- `resolve_citation(...,source="E04",line=1)` ne renvoie qu’un fait structuré cité dans cette vue, par exemple `git.source / TEST / FAIL` dans le banc de contradiction. L’alias reste local à la remise. Un résultat d’une autre tentative, un alias non cité et STOP sont refusés ; aucun audit privé, URL, extrait ni identité dans la vue générale.
- **9/9 tests directs à ce pin**. Le schéma privé est V2 et la forme de la projection visible est inchangée. Aucun nouveau candidat M03 signé n’est revendiqué par ce module ; M02 peut reprendre l’interface dans son propre raccord DEV.

**Garde de remise et contenu re-scellé : 11/11.** Deux contrôles supplémentaires reproduisent une révocation entre contrôles et retour, un candidat édité puis re-haché et un reçu non confirmé même si ses compteurs concordent. Les trois refus ne nécessitent aucune modification du lecteur ni du produit ; le terminal reste local au banc.

## Qu’est-ce qui a changé entre deux avis ?

Le comparateur `compare_companions` relit uniquement les projections déjà scellées sous deux autorisations indépendantes. Une copie qui déplace un repère de citation sans changer la preuve ne produit pas de changement. Une contradiction admissible produit un changement limité à `git.source`, avec les deux repères de la vue actuelle et la prochaine action. Il refuse de réutiliser un historique dont le droit a été retiré, même si le nouvel avis est visible. **3/3 tests**, chacun construit les deux dossiers Git fictifs via le banc éprouvé. Aucune nouvelle fonction exposée au réseau ni lecture à la comparaison.

## Consommation par la file signée et Hermes

[M02, PR #138](https://github.com/fahimahmedb/JARVIS/pull/138) a réellement branché l’API M04 au contrôleur existant en DEV : [reçu immuable f657d36](https://github.com/fahimahmedb/JARVIS/blob/f657d36a9c42d739331357e562a88b0fae5f0425/evidence/dot/m02-l06-native-20261217/signed-advice-native.json). Une lecture initiale et une vérification par dossier ; le compagnon est scellé sur le reçu privé validé de la même tentative, après commit. L’appel au vrai Hermes a lieu **hors bail**, avec fournisseur simulé. Le reçu indique un appel d’outil et deux tours pour la décision, aucun usage actif inventé ni action autorisée.

Ce banc sur **trois fixtures à preuves ajoutées**, identiques entre elles en compteurs (7/19/3), est distinct du [scénario de charge M04 historique fictif 7/19/2](https://github.com/fahimahmedb/JARVIS/blob/dd6fbc170e564190e78615f680379a0e7e8ad3f0/dev/m03/evidence/l06-representative-queue.synthetic.json). Une preuve contradictoire modifie l’action, une copie ne la modifie pas. Les trois propositions adverses sont refusées. STOP bloque le vrai readback du banc M03.

Restent hors preuve : la conservation/relecture du **compagnon de décision** après mort du processus (le [compteur M03](https://github.com/fahimahmedb/JARVIS/blob/2f448d26b397aacdab5a19855fc182afab78f15b/dev/m03/evidence/l06-worker-process-exit.synthetic.json) a sa preuve propre), le modèle Qwen réel avec sources admises, l’acheminement privé sur iPhone et toute autorité de déploiement. La revue indépendante M06 du pin 67a67dd (9/9) s’applique au composant M04, pas à ce raccord complet.

## Reprise de l’avis : format portable, pas une nouvelle base

Le composant M04 fournit des octets privés canoniques bornés ; le service propriétaire décidera séparément de la conservation des pins, de l’ordre de publication et du mécanisme de stockage. La réouverture ne donne jamais autorité : elle exige une nouvelle lecture authentifiée du résultat, le même reçu et une autorisation toujours valide.

**3/3 tests de reprise, 39/39 avec lecture/avis/diff.** Un processus enfant temporaire écrit en 0600, fsync, puis s’arrête par SIGKILL. Après disparition du dépôt de test, la lecture indépendante des octets complets restitue exactement le même avis sous garde. Avec une écriture incomplète suivie du même arrêt, un reçu différent, une tâche non terminée ou une autorité retirée, rien n’est affiché. Aucun contenu source n’est rouvert. La réponse authentifiée du contrôleur est simulée dans ce banc : ni les checkpoints actuels du service M03, ni la persistance du compagnon dans #138, ni un démarrage Oracle réel ne sont qualifiés par ce test.

`python3 -B -m unittest -v dev.m04.test_bound_advice_checkpoint`

## Trois coupures avec le vrai contrôleur signé M03 (banc isolé)

[Reçu de l’essai](evidence/signed-advice-restart-l06.synthetic.json) et [27 fichiers de code épinglés et recalculés](evidence/signed-advice-restart-pins.json). Le lecteur M04 et le vrai gestionnaire de tâche M03 ont vérifié le dossier Git fictif de sept pièces. Trois bases et signatures de test indépendantes, trois processus arrêtés par SIGKILL dans des fenêtres distinctes :

| Arrêt | Après redémarrage du lecteur |
|---|---|
| Après production d’un candidat, avant commit M03 | Un bail, zéro reçu, aucune remise d’avis. |
| Après commit M03, avant sauvegarde du compagnon | Un bail, un reçu et seuls les compteurs authentifiés sont visibles ; aucun avis reconstruit par supposition, aucune relance. |
| Après sauvegarde complète du compagnon | Un bail, un reçu. Après retrait du dépôt fictif, un **autre processus** relit le reçu signé et récupère la même abstention sur la contre-preuve, sans relecture des sources. STOP bloque ensuite cette récupération. |

Cette preuve concerne un banc Linux local avec checkpoint privé et fsync du fichier, pas l’implémentation actuelle du service déployé, l’atomicité entre deux persistances, la perte d’alimentation, l’isolation contre un acteur qui possède les deux répertoires, la production, un redémarrage d’Oracle ou un usage sur iPhone. Les trois cas n’utilisent ni modèle ni infrastructure réelle. M03 n’a reçu aucune nouvelle table ou commande. Entre reçu et compagnon, un résultat sans avis est un état honnête, pas un motif de rejouer la lecture.

Rejeu : dans un scratch DEV privé, prendre le checkout de cette branche, superposer **seulement** les sept fichiers M03 du commit indiqué dans le manifeste, comparer les 27 blobs, puis lancer `python3 -B -m dev.m04.signed_advice_restart_fixture`. Le script crée et détruit uniquement ses propres dépôts, clés fictives, fichiers et bases temporaires ; ne lui fournir aucun dossier réel.

**Consommateur décision :** `recover_authorized(root) -> (visible, authorized)` permet de juger dans le **nouveau processus** sans transposer un stdout en autorisation. La vue complète est strictement égale à la projection d’avant arrêt. Le rappel contrôle le vrai readback signé du même reçu et devient faux si STOP intervient après récupération, même si la vue était encore en mémoire. Les trois chemins ont été rejoués dans de nouveaux états fictifs après cet ajout.

## Avis et renvoi après sortie, sous le même droit

M04, [consigne en vigueur](../../docs/JARVIS-Realignement-Agents-2026-12-17.md#M04). `recover_session(checkpoint, read_current_result=..., **authority)` ouvre l'avis expurgé et un rappel serveur `resolve(source,line)`. Il vérifie le reçu M03 authentifié avant et juste après l'ouverture et chaque renvoi. Un repère n'est valable que pour la vue et le destinataire que le serveur tient encore ouverts. Le rappel ne reçoit ni corpus à relire ni nouveau bail à réclamer. Le serveur ne doit jamais recréer un droit depuis le JSON public, exposer les pins, ni conserver le rappel sous une nouvelle époque de vue. Aucune modification du reçu M03 ni de son schéma public.

| Demande fictive (7 pièces, 19 recherches, 3 termes, 3 lignes, 3 occurrences) | Conclusion retrouvée | Justification visible dans ce banc |
|---|---|---|
| Nominal | L'usage reste non établi. Vérifier l'usage sur une demande admise. | Exigence, déclaration et test archivé distincts ; test git.source positif E03:2. |
| Copie du même journal | Même avis, mêmes renvois et mêmes faits autorisés. | La copie ne crée aucune seconde observation ; la référence canonique E03:2 reste stable. |
| Test contradictoire distinct | Abstention pour git.source ; réconcilier la preuve avant de déclarer l'outil opérationnel. Les quatre autres lignes ne bougent pas. | E04:1 établit un échec consigné distinct du positif E03:2. Aucun des deux ne démontre l'usage actuel. |

[Reçu des trois nouveaux processus lecteurs](evidence/signed-advice-citations.synthetic.json), [empreintes de l'assemblage exact](evidence/signed-advice-citations-pins.json). Pour chacun : une admission, un bail, un reçu, suppression du dépôt fictif avant le processus de relecture. Le passage par un autre avis à compteurs égaux est refusé. STOP refuse le renvoi gardé en mémoire et bloque la réouverture ; un test unitaire retire le droit après le premier contrôle du renvoi et avant son retour. 19 tests unitaires verts ; les trois arrêts antérieurs du témoin de reprise passent encore. Aucun modèle, corpus réel, Oracle, envoi privé, navigateur ni application iPhone dans cette preuve. La garde en production reste à réaliser par le serveur propriétaire (vue et époque courantes, invalidation et remis sous droit). M03 conserve la route de relecture ; M05 réutilise la sortie et contrôle l'époque de la vue ; M06 peut rejouer à partir des pins. La décision directe après reprise est déjà consommée côté M02 par [5114d18](https://github.com/fahimahmedb/JARVIS/blob/5114d18b001045bcbd17c2a1f5afc7cb1341aa66/evidence/dot/m02-l06-native-20261217/recovered-direct.json) sur le checkpoint antérieur compatible.

Rejeu DEV : superposer les sept fichiers M03 des empreintes, utiliser les fichiers de ce commit (pas les deux anciennes implémentations) puis exécuter `python3 -B -m dev.m04.signed_advice_citations_fixture`. Les données sont générées et consommées dans le seul dossier de test.

## Avis métier consommé par la vraie route M03 : le renvoi qui justifie la décision

La [route M03 #140](https://github.com/fahimahmedb/JARVIS/pull/140) vérifie la même ligne SQLite sous le droit du destinataire et en dehors du processus d’écriture. Son premier témoin cite une exigence (E01) pour éprouver la durée de vie du renvoi. [La recette métier M04 suivante](evidence/m03-decisive-citation.synthetic.json) vérifie dans cette route la **preuve qui change l’avis**.

- Nominal et copie : E03:2 atteste le TEST/PASS de `git.source`, E04:1 est refusé. M02 propose de vérifier l’usage en pilote.
- Contradiction : E03:2 et E04:1 attestent respectivement le TEST/PASS et le TEST/FAIL distinct. M02 demande de réconcilier la preuve. L’usage actuel reste inconnu.
- Le lecteur est un nouveau processus, aucun dépôt fictif n’est encore présent. Les cinq compteurs restent 7/19/3/3/3. Le renvoi devient indisponible après révocation et dès la fermeture de sa transaction, même si une nouvelle transaction autorisée s’ouvre. Une tentative et un reçu par cas, base inchangée. Aucun modèle, iPhone, réseau, Oracle ou dossier réel.

[32 blobs superposés et empreinte du témoin](evidence/m03-decisive-citation-pins.json). Rejouer sur cet assemblage avec `python3 -B -m dev.m04.m03_decisive_citation_fixture`. M03 peut citer cette recette comme consommation métier ; M05 peut refaire le lien visuel exact, en DEV seulement.

## Avis indisponible dès la lecture : sept pièces valides, une exigence absente

La première génération de ce banc bloquait **tout** si le dossier n’incluait pas une exigence structurée pour chacun des cinq outils. C’est utile quand un avis complet est imposé, pas quand le contrat demande de rendre les seuls faits vérifiés. `prepare_with_summary(..., count_only_if_basis_missing=True)` permet au contrôleur DEV d’opter explicitement pour le second cas. Le mode strict reste le défaut. La demande et le modèle ne peuvent pas activer l’option.

| Même volume et mêmes compteurs, un bail et un reçu par demande | Ce que le destinataire authentifié reçoit |
|---|---|
| Les cinq exigences existent | `BOUND_M04_ADVICE`, avis et preuves limitées à cette vue. |
| Git vérifié mais la carte d’exigence `git.source` manque | `COUNT_ONLY` : 7 pièces, 19 recherches, 3 termes, 3 lignes, 3 occurrences. Aucun avis, checkpoint, citation ou contrôle du service déduit. |
| Blob modifié, garde STOP, repère malformé ou double déclaration ailleurs | Refus. Le mode optionnel ne transforme pas ces erreurs en comptage. |

Une seule vérification de sept objets ; aucune relecture des sources à la remise. Le résultat sans preuve garde le reçu littéral natif intact, sans replay. Message possible pour le destinataire : « Lecture vérifiée. L’avis n’est pas disponible pour cette demande ; ces chiffres ne permettent pas de conclure sur l’usage. » Aucun nom de pièce privée n’est nécessaire dans le rendu générique.

### Scellage privé avant accès du destinataire

Pour son futur wake, M03 réutilise `seal_from_committed(..., verified_result=..., may_seal=...)` **après** validation interne de la ligne réellement commitée, des épingles du bail/de la preuve et du droit producteur encore valide. Le résultat ne provient ni du modèle ni d’un faux readback public. `private_checkpoint_bytes(..., may_checkpoint=...)` produit les mêmes octets privés, sans exiger que le service possède le wire signé destinataire ; il ne constitue jamais une autorisation de lecture. Le vrai `advice_for_current` et le droit destinataire demeurent obligatoires pour la remise. Rien à écrire si le candidat vaut `None`. Aucun writer ou mécanisme de stockage nouveau dans M04.

[Recette DEV et empreintes](evidence/optional-documentary-basis.synthetic.json) : 5 nouveaux tests, 27 au total sur le même assemblage et rejeu du renvoi décisif (exit 0). Le test privé prouve l’égalité octet à octet avec le chemin antérieur et le refus en cas de compteurs/autorité discordants. Le futur wake automatique appartient à M03 et n’est pas revendiqué ici. Aucun corpus réel, usage réel, modèle, Oracle, iPhone ou déploiement.

## Engagement métier : test consigné en échec, test non établi et test positif

« Vérifier l’usage » n'est pas la prochaine action si la recette est absente ou si un TEST/FAIL est déjà consigné. L'avis énonce ce qui manque ou ce que montre la pièce, sans transformer une preuve de test en disponibilité réelle du service. Le schéma V1 et les motifs de refus ne changent pas.

| Même comptage (7/19/3/3/3) | Fait disponible dans cette vue Git | Action M04, sur `git.source` |
|---|---|---|
| Test positif consigné | TEST/PASS E03:2 | Vérifier l'usage sur demande admise ; ne pas l'annoncer opérationnel. |
| Seul test en échec | TEST/FAIL E03:2 | Expliquer l'échec consigné avant de vérifier l'usage. |
| Aucun test consigné dans les pièces admises | Pas de référence TEST pour `git.source`. E01:2 prouve l'exigence seule, ce n'est pas une preuve d'absence universelle. | Retrouver une preuve de test avant de vérifier l'usage. |

[Projections expurgées et renvois exacts](evidence/first-documentary-test-gap.synthetic.json), [empreintes](evidence/first-documentary-test-gap-pins.json). Trois dossiers recréés et trois processus récepteurs distincts sur la même API native M03 signée ; pas de source rouverte ni de bail supplémentaire. La règle directe M02 actuelle ne choisit pas d'action pour les deux nouveaux cas (`RULE_NOT_DETERMINATE`, aucune autorité). L'interface M05 doit conserver son comportement neutre si son profil n'admet pas encore ces statuts ; un ancien repère peut désigner une autre ligne dans la nouvelle vue et ne doit pas servir de référence pour une autre demande.

[Premier wake M03 autonome](https://github.com/fahimahmedb/JARVIS/blob/8d737a42c9fd0047417918cc059df92f3078d971/dev/m03/evidence/authorized-advice-wake.synthetic.json) : consommation séparément attestée des API et du mode optionnel **au pin précédent c080e55**. Ce lot ne change pas le wake ni le contrat de transport. Pas de modèle, Oracle, iPhone, dossier réel ou disponibilité de production démontrés. Rejeu du nouveau lot `python3 -B -m dev.m04.first_documentary_test_gap_fixture` sur les overlays du manifeste ; la contre-épreuve historique PASS+FAIL du renvoi décisif passe encore.

## Mandat 18 h 05 : ne pas confondre une preuve sur cinq outils avec un cas git.source

**Écart constaté.** La formulation, les renvois et la garde étaient vérifiés jusqu'à la vue pour `git.source`, mais cette recette ne démontrait pas les quatre autres outils exigés par le mandat. Le consommateur M05 657c8cb sélectionnait toujours la ligne git.source. Lorsque seul task.verify ou git.manifest avait réellement échoué, ou que la recette Python manquait, l'écran disait de vérifier l'usage de git.source. En cas de contradiction sur project.status il n'affichait que des faits. Les garde-barrières, les compteurs et les citations côté serveur restaient valides ; c'est l'orientation métier qui n'allait pas.

**Correction de méthode.** Reprendre directement le wake M03 fcc27e2, la relecture native et le consommateur M05 exacts. Pour les six demandes distinctes du même gabarit et aux mêmes compteurs, vérifier que la priorité constatée arrive à la première action, pas seulement que l'HTML ou le comptage existe. Ce lot ne redéveloppe ni lecteur, ni wake, ni méthode de stockage, ni rendu. R08 n'est pas le chemin de contournement : la comparaison déterministe a une [revue indépendante séparée](https://github.com/fahimahmedb/JARVIS/blob/a3070754843586c9bc7b1cb7549b925baaaeb9b2/dev/m06/R08-SCOPED-READ-INDEPENDENT.md), pas de gain Astra ni activation.

| Preuve réellement relue après le wake | Ancienne recommandation à remplacer | Recommandation attendue |
|---|---|---|
| Tout est testé positivement | Vérifier l'usage de git.source | Conserver le nominal. |
| TEST/FAIL sur git.manifest ou task.verify (cas séparés) | Vérifier l'usage de git.source | Examiner l'échec sur l'outil concerné et citer son TEST/FAIL. |
| Aucun test pour python.syntax dans les pièces admises | Vérifier l'usage de git.source | Rechercher la preuve de test ; seul le PLAN est citable pour étayer ce que l'on sait. |
| project.status contradictoire, avec ou sans échec task.verify | Avis indisponible | Réconcilier d'abord project.status ; citer son PASS et son FAIL, sans présenter l'échec moins prioritaire comme la première action. |

[Cas exacts, projections expurgées et anciennes sorties](evidence/cross-tool-advice-before.synthetic.json), [44 blobs de l'assemblage](evidence/cross-tool-advice-before-pins.json). Chaque dossier passe par un seul wake signé, puis un seul bail/reçu ; les sources ont disparu avant la remise, le worker n'avait pas le jeton du destinataire et la file n'est pas modifiée par la consultation. Pas de comparaison basée sur des compteurs seuls. M05 prend le correctif de rendu sur sa branche. Rejouer chez le consommateur après ce correctif avec `python3 -B -m dev.m04.cross_tool_advice_fixture --view-expectation corrected` ; le témoin préalable prend `old`. Le parcours est DEV local, sans navigateur réel, Oracle, modèle, iPhone, pièce originale ni déploiement.

### Correction de présentation consommée et recette des renvois

[M05 #131 / 736e66d, réception du banc des six dossiers](https://github.com/fahimahmedb/JARVIS/blob/736e66d2300281a179407638920c09e64953544b/dev/m05/lease-readback/cross-tool-corrected-receipt.json) : **6/6**, aucune orientation erronée ni avis masqué à tort. La contre-épreuve n'est pas rejouée une troisième fois. [Recette M04 des seuls renvois restant à établir](evidence/cross-tool-citations-after.synthetic.json), exécutée sur le wake natif et la remise locale au pin corrigé, **3/3** :

- **Python sans test** : un seul renvoi HTML mène à « Le plan spécifie python.syntax ». Un vrai test voisin de task.verify n'est pas recyclé sous le nom Python.
- **Project contradictoire + échec secondaire** : les deux ancres de l'avis désignent le PASS et le FAIL de project.status. L'échec réel de task.verify ne devient ni justification ni priorité de cet avis.
- **Deux mentions discordantes de la même exécution** : le serveur distingue la contradiction d'identité du conflit de deux exécutions. Le nombre de preuves indépendantes est indéterminé, pas deux. Le profil de remise n'interprète pas ce cas : compteurs signés, aucune recommandation ni ancre. Il n'y a pas de raison de masquer le résultat littéral autorisé.

Le code lecteur, le wake et le schéma public ne changent pas ici ; ce sont des fixtures et une recette. Aucune conclusion de marche actuelle, décision exécutée, appel modèle, exposition réseau ou réception sur iPhone. Les trois dossiers ont chacun les mêmes 7/19/3/3/3 et une seule tentative ; aucune source n'existe dans le lecteur après retrait et la base n'est pas modifiée par la remise locale. [Empreintes des 45 blobs](evidence/cross-tool-citations-after-pins.json). Rejeu réservé aux fixtures : `python3 -B -m dev.m04.cross_tool_citation_acceptance`.

## M04 — une preuve de forme documentaire, sans code de test dans les pièces

**Écart utile après le raccord du résultat.** Jusqu'ici, le producteur natif ne construisait son avis que depuis des lignes `JARVIS_FIXTURE_EVIDENCE` injectées dans les pièces fictives. Cela prouvait le rapprochement des pièces et du reçu, pas la lecture d'un dossier rédigé. Le nouveau profil d'essai lit une table Markdown d'exigences, une liste de déclarations de livraison et un journal de forme pytest avec numéro d'exécution. Il ne valide pas de prose arbitraire, ne fait pas confiance à un exemple recopié, ne prétend pas authentifier les auteurs et ne réclame jamais plus de droits.

**Pas de nouveau lecteur, cartes ni stockage.** `prepare_with_summary(..., evidence_profile=PROFILE)` garde le lecteur Git exact, le bail, le même résumé, les sept lectures pendant la vérification, les cartes, le scellage et la remise. Le mode existant est le défaut. La recette sélectionne le profil **dans le producteur de test** (pas dans la demande, le modèle ou le navigateur) tout en utilisant le vrai wake M03. Elle ne modifie pas le service M03 ni la forme M05. Les cinq dossiers sont fictifs, gardent leurs 7/19/3/3/3 et une tentative/reçu chacun.

| Dossier | Action reçue |
|---|---|
| Spécification, livraison et test positif consignés | Vérifier l'usage, pas l'annoncer établi. La règle directe M02 confirme l'avis sur ce reçu, sans modèle. |
| Même journal cité dans deux pièces | Même avis et même fait au même renvoi, un seul test compté. |
| Test distinct négatif | Réconcilier la contradiction, avec un PASS et un FAIL réellement retrouvés. |
| Un PASS ne figure que dans un exemple hors du journal | Aucun test de git.source démontré ; l'exigence seule est citée. M02 ne prétend pas confirmer un jugement. |
| Le producteur n'a pas choisi ce profil | Seulement les compteurs signés ; aucune décision n'est déduite des chiffres. |

[Résultat complet M03→M04→M05](evidence/textual-sources-wake.synthetic.json), [49 blobs et recette](evidence/textual-sources-wake-pins.json). `python3 -B -m dev.m04.textual_evidence_wake_fixture` exit 0. 5 tests du format, 32 tests au total ; un journal malformé, une ligne `SKIPPED` et un bloc tronqué ne se transforment pas en PASS. Les sources sont retirées avant la relecture. Le passage au réel demanderait un format réellement admis par le propriétaire et la preuve de provenance du journal ; on ne suppose pas que les sept pièces réelles sont conformes et on ne les rouvre pas. Rien n'est déployé ; aucun modèle, iPhone, Oracle ou transport privé réel dans ce lot.

## M04 — transmettre les faits autorisés, pas la décision du modèle

**Après [le constat indépendant SABLE](https://github.com/fahimahmedb/JARVIS/blob/d48b0e92f605962fbab0df85965f2cedfb55c9f2/dev/m06/holdout/SABLE-INDEPENDENT-RESULT.md)**, ne pas refaire un essai du modèle pour cette tâche. L'écart M04 était de pouvoir fournir au consommateur des faits de même reçu et dont chaque renvoi reste vérifié, sans lui remettre en entrée la conclusion attendue ou une preuve brute. Le [wake M03 a depuis consommé le profil de texte à l'entrée normale](https://github.com/fahimahmedb/JARVIS/blob/13d7edc29f76b972ac9328e808517b7706149d01/dev/m03/evidence/native-textual-profile.synthetic.json), sans patch de sémantique et sans option dans la demande ; c'est cette entrée native qui est utilisée ici.

`for_decision(admitted, native_recheck, *, requested_tools, may_release)` sous le fence courant donne un packet `JARVIS-M04-AUTHORIZED-DECISION-FACTS/1` : seulement les outils sélectionnés par l'appelant autorisé, exigences, déclarations et tests avec leurs références validées. Aucun texte de recommandation, identifiant brut de réplication/exécution, reçu/bail/révision, extrait ou compte ne part dans le packet. Les états des tests distinguent résultat contradictoire et identité non résolue sans inventer des indépendances. La règle fermée de M02/LISIÈRE reste distincte ; ces états ne sont pas un moyen de fabriquer les identifiants qu'elle exige pour une décision. Usage et état actuel restent non vérifiés. `COUNT_ONLY` ne renvoie aucun packet.

**Recette M04 au point de remise**, [trace des six dossiers fictifs](evidence/authorized-decision-facts.synthetic.json), [52 blobs exacts](evidence/authorized-decision-facts-pins.json) :
- Même comptage 7/19/3/3/3, un seul bail/reçu par demande. Copie : même état et renvoi ; FAIL distinct : deux constats; exemple cité seulement : pas de TEST; identité discordante : ne signifie pas deux tests distincts. Aucune source rouverte.
- Même chiffres d'un autre reçu, renvoi désignant un autre outil, retrait du droit avant retour et ancien fence : refus. Le champ de test est toujours un tableau de références vérifiées ; le destinataire ne choisit pas les droits.
- La réponse SABLE **exactement archivée** sert de témoin négatif, sans retouche, ni nouvel essai. Elle ne peut pas tenir lieu de reçu/faits ; même passée au callback de décision de test, elle ne modifie aucun octet du cadre M05 par rapport au même résultat sans callback. L'avis indépendant reste M04 lorsque justifié, les compteurs seuls lorsque c'est tout ce que le contrat permet. Pas de donnée brute du modèle rendue.

Les choix de décision ou de replanification restent à M02, la nouvelle épreuve indépendante à M06 ; aucune donnée d'évaluation future n'est lue ici. Le producteur DEV ne publie rien de nouveau vers le réseau. Aucun accès aux pièces réelles, appel modèle, Oracle, iPhone, déploiement ou nouvelle autorité. Pour reproduire dans les sources épinglées, extraire le seul champ `capture.native_final` du [fichier figé](https://github.com/fahimahmedb/JARVIS/blob/db6a4e6a4fd545a5726f8af14e6015c947e8f0d9/evidence/dot/m02-sable-oracle-20261217/native-capture.synthetic.json) sans ajouter de retour ligne, le passer **sur stdin** à `python3 -B -m dev.m04.authorized_decision_facts_fixture bf89656c7d7337077143c573e7f047d83c42dfc5dc1f4217b5f587af4eb41d5d`. Exit 0.

### Efficience : résoudre seulement les faits de la question admise

Sur le **même** reçu issu du réveil natif, la question ciblée `git.source` résout trois renvois (PLAN, déclaration de livraison, TEST). Une vérification des cinq outils en résout quinze. Les faits de `git.source` sont exactement identiques entre les deux, sans retoucher la base, relancer la tâche, ouvrir à nouveau les documents ou appeler un modèle. Aucune autre ligne n'est incluse dans le paquet ciblé. Il s'agit du **nombre de renvois contrôlés**, pas d'une mesure de latence ou d'inférence. [Preuve](evidence/authorized-fact-slice.synthetic.json), `python3 -B -m dev.m04.authorized_fact_scope_cost_fixture`.

## Ecart M04 corrigé : un même journal retitré ne gagne pas cinq preuves

Le cas acquis ne changeait pas le champ `Run`. J'ai exécuté le banc natif sur une copie intégrale dont seul le titre d'exécution et l'ordre des lignes changent. **Avant correctif : chaque outil héritait de deux références pour la même table archivée. Après : une seule référence par outil, et les faits remis sont identiques au nominal.**

Le profil textuel opt-in rapproche le tableau complet des résultats structurés **uniquement dans les pièces à l'intérieur du même reçu admis**. Il ne crée pas d'identité d'exécution réelle. Un extrait ou un tableau différent n'est pas déclaré identique. Un même identifiant déclaré avec des résultats opposés laisse le nombre d'exécutions indépendantes inconnu ; deux constats d'archives distincts et opposés gardent leur contradiction. Si de véritables exécutions produisent la même table, ces documents seuls ne démontrent pas leur indépendance ; il faut une provenance distincte.

[Avant/après, mêmes 7/19/3/3/3](evidence/textual-archive-identity.synthetic.json) : deux cas avant, quatre après ; **10 → 5 renvois TEST** sur la copie intégrale, pas une mesure de temps. Le vrai wake est configuré à l'empreinte de la demande test, un seul bail/reçu, aucun réaccès aux documents. **35 tests passent**, [54 empreintes](evidence/textual-archive-identity-pins.json). Rejeu `python3 -B -m dev.m04.textual_archive_identity_fixture --expect corrected` avec les sources du manifeste. Pour `old`, remettre le code M04 de production au pin précédent tout en gardant uniquement les deux fichiers de fixture ciblés. Aucune modification de la recette iPhone convenue, ni du moteur, du paquet déployé ou de la qualification SABLE. Pas de corpus réel, Oracle ou nouveau déploiement.

**Effet pour le consommateur M02.** Sur le vrai même reçu, le [consommateur M02 exact 369a](https://github.com/fahimahmedb/JARVIS/blob/369a18316ec1eea7b6897d70bc4342e8f7651740/dev/m02/authorized_closed_advice.py) accepte le conseil accompagné du seul renvoi (E03:4). Il rejette la proposition pourtant bien formée qui cite encore E04:6, seul ou avec E03:4. Aucun conseil de remplacement automatique, aucun effet sur le dossier. [Témoin signé et versions](evidence/archived-reference-consumer.synthetic.json), `python3 -B -m dev.m04.archived_reference_consumer_fixture`, exit 0. Une seule tentative d'origine, pas de relance, modèle, vraie donnée ou changement d'interface.
