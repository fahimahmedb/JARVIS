# Cartes de preuve M04 : la bonne preuve avant la conclusion

Le [parcours M03–M04–M06](../m03/MANUAL_REVIEW_HANDOFF.md) garantit le rattachement au plan et le recalcul littéral. Les cartes ajoutent ce qu’un simple total d’occurrences ne peut pas faire : aiguiller chaque citation, à son bon niveau, vers la personne ou la fonction qui devra juger de son sens.

- Une **spécification** peut documenter une exigence.
- Un **journal archivé** peut donner un passage à relire sur un test. Le registre de livraison est un index, pas un deuxième journal. Plusieurs cartes sur le même journal ne deviennent pas plusieurs exécutions.
- Une **activation réelle** reste non établie par ce parcours hors ligne, même si les phrases correspondantes existent.
- Une question non posée, une chaîne absente et une occurrence sur une ligne non retenue restent trois états distincts.

La [politique du lot 06](plans/L06-capture-evidence-policy.json) fixe les rôles et ancres à contrôler avant la lecture. Son empreinte et celle du plan se conservent séparément du dossier. Les rôles des pièces sont choisis dans cette politique, par sa source approuvée ; le programme ne déduit pas le type de pièce d’un nom de fichier ou d’une phrase. Les identifiants de carte indiquent une question à traiter, pas une affirmation vérifiée. Un code de sortie 0, ou le statut global `EVIDENCE_ROUTED`, signifie seulement que les cartes ont été produites : lire le statut de chaque carte avant tout usage. Le statut le plus fort est `LITERAL_ANCHOR_VERIFIED_SEMANTIC_REVIEW_NEEDED`. Le résultat contient les coordonnées LF et les marqueurs retenus, ainsi que les empreintes des pièces sources, pas les extraits. Traiter ces métadonnées comme privées si le corpus l’est.

```sh
python3 -B -m jarvis.m04_evidence_cards \
  --dossier dev/m04/plans/L06-capture-f4c015a.json \
  --expected-plan-sha256 81b6542546b6537788abda0eed4bea2649184db25ea0e5428b5a41814cb413b5 \
  --policy dev/m04/plans/L06-capture-evidence-policy.json \
  --expected-policy-sha256 5a706b86d73341b6e4f2d39316817f7a52f22e3fe30ea2f16585f5f260777c7a \
  --capture "$CAPTURE_AUTORISEE"
```

La commande ne prépare pas de capture, ne donne aucun droit et ne lance pas une mission de service. Aucun jeton ni réseau. À exécuter uniquement sur une capture de confiance déjà autorisée pour ces sept pièces. [Réponse de préparation sourcée](https://github.com/fahimahmedb/JARVIS/blob/ed3dbc938d12e0f50edc4ee198a9aafe6de4cf34/dev/m04/plans/L06-lecture-sourcee.md) : le dossier documente la livraison de cinq outils et consigne cinq tests ciblés à l’époque, sans établir la disponibilité actuelle. Les observations préparatoires ont été recoupées par M06 ; ce n’est ni le reçu de cette commande ni une recette de production.

```sh
python3 -B -m unittest -v dev.m04.test_evidence_cards
```

**Recette DEV : 8/8.** Producteur M04, rattachement M03 et relecture M06 réels sur un lecteur de documents **synthétiques en mémoire**. Les tests exercent le point d’entrée CLI (lecture locale substituée), vérifient la distinction exigence / test / activation, refusent les mutations de contrat et de provenance, et font refuser par M06 une fausse ligne qui conserve une remise M03 cohérente. Le plan réel et la politique ont seulement passé les parseurs, sans exécuter la lecture documentaire. Aucun changement de la file, ni fusion, ni déploiement.

**Relecture indépendante M06 sur disque.** La [recette M06](https://github.com/fahimahmedb/JARVIS/blob/66c45a9670af02e410c53f03c2e9875d5cc9e97a/dev/m06/run_archived_evidence_cards_check.py) exerce la vraie CLI sur une archive physique de sept fichiers fictifs, 696 062 octets : huit cartes ont leur statut attendu. Retirer le journal de l’archive déclenche le refus (code 2, aucune sortie de résultat). Cet essai ne lit pas le dossier réel.
