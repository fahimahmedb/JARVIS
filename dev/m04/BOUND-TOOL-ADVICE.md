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
