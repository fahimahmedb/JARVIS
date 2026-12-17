# M04 | Un dossier ciblé, sans faire passer le non-vérifié pour une absence

**Usage nouveau.** La [demande M04 figée](PLAN.md) cherchait les mêmes termes dans toutes les pièces. Pour préparer une décision, un mandat, un cahier de tests et un journal ne répondent pas aux mêmes questions. Le nouveau [pilote dossier](../../jarvis/m04_dossier.py) décide de ces recherches **avant lecture**, conserve le périmètre et les références, et laisse un résultat indéterminé lorsque la bonne pièce n’a pas été interrogée. Le mode existant et son reçu ne changent pas.

## Démonstration en une commande

Depuis une copie DEV isolée de cette branche, à la racine, avec Git et Python 3.12 :

```sh
python3 -B -S -m dev.m04.run_dossier
```

[Le lanceur](run_dossier.py) fabrique **sept documents fictifs** de la taille des pièces du premier dossier envisagé, soit 696 062 octets. Aucun octet réel du dossier n’est intégré à la fixture. Une demande choisit des mots différents par pièce tout en suivant deux questions principales et un seuil de trois contenus distincts. La commande affiche un résultat lisible ; les extraits ne sont pas exportés.

| Libellé principal | Sur les pièces demandées | Ce qu’on peut dire |
| --- | --- | --- |
| `L06=ADMIS` | trois contenus confirmés, un non interrogé | seuil de trois atteint, pas besoin de cette quatrième vérification pour le comptage |
| `L06=REFUSÉ` | deux contenus confirmés, une annexe non interrogée | de deux à trois, seuil encore indéterminé |

Le contrôle manuel compte 47 pages, plus 7 recherches groupées, donc 54 observations locales estimées. Il mesure le plan par rapport au plafond du profil DEV (128), pas des GET, des secondes ou des tokens. Chaque pièce présente au moins un résultat littéral, ce qui ne suffit pas à lui donner une citation M06.

## Préparer puis relire un dossier autorisé

Le fichier JSON fixe le dépôt `fahimahmedb/JARVIS`, le commit exact, le mode (`LOCAL_MAIN_ONLY` ou `HISTORICAL_CAPTURE_ONLY`), la question `objective`, les `primary_queries` et le `minimum_contents`. Son `schema` vaut `JARVIS-M04-DOSSIER/1`. Une entrée de `sources` contient **`path`, `blob_oid`, `sha256` et `queries`**. Les deux à quatre `primary_queries` sont demandées chacune dans au moins une pièce. Au plus quatre termes par pièce, trois lignes LF gardées par terme, huit pièces et 4 Mio de texte. Une pièce avec `queries: []` reste non interrogée. Le profil de service DEV examiné est plus strict : sept pièces au plus, au moins une citation valable par pièce.

Avec une copie de confiance déjà sélectionnée **et l’empreinte du fichier de demande vérifiée séparément** :

```sh
python3 -B -S -m jarvis.m04_dossier --repo-root /chemin/de/la/copie \
  --dossier dossier-m04.json --expected-plan-sha256 EMPREINTE_REÇUE --texte
```

Pour une capture historique déjà autorisée, choisir le mode correspondant dans la demande et remplacer `--repo-root` par `--capture`. Retirer `--texte` pour voir le reçu : bornes par terme, provenances, références LF, estimation de lecture et objet `question_candidate`. Ce dernier expose la sélection exacte à une future revue ; il n’inclut ni identité autorisée, ni numéro de tâche, ni `request_origin`, et ne peut pas lancer un service. Une empreinte identifie des octets, elle n’accorde aucune permission. Une copie est différente du HEAD distant ; une capture ne doit pas être présentée comme fraîche.

Les résultats portent sur des **correspondances exactes**, pas sur la vérité d’une phrase. Une étiquette commune ne rend pas deux pièces indépendantes. Les copies identiques comptent une seule fois. Remplacer un chemin non interrogé par une autre pièce, même quand les comptes finaux sont identiques, change la demande et les références. Une version modifiée, une discordance SHA‑256 d’une source ou une dérive du HEAD interrompent une lecture sans rapport partiel.

## Essais de la chaîne intégrée et d’Astra

Dans une copie isolée du [candidat M03 au commit 5f03821b](https://github.com/fahimahmedb/JARVIS/tree/5f03821b2587c248bbd070a771729c05287cbd6f), ajouter les fichiers M04 indiqués dans [les empreintes de composition](dossier-pins.json). Ne pas substituer d’autres versions des modules épinglés. Pour l’option Astra, ajouter les deux modules du [candidat M02 bd78023a](https://github.com/fahimahmedb/JARVIS/tree/bd78023abb257308899017726f5a4b86597d6d85) et les deux sources de calcul [Astra 44661d5e](https://github.com/fahimahmedb/JARVIS/tree/44661d5efa3892cd41492a4eeab87c9da9242ea4), à leurs chemins exacts dans les empreintes.

```sh
python3 -B -S -m dev.m04.run_dossier --cycle --astra
python3 -B -S -m dev.m04.run_dossier --cycle --astra --counterfactual
python3 -B -S -m dev.m04.run_dossier --cycle --no-match
```

| Cas joué | Résultat M03/M06/M05 | Observation supplémentaire M02/Astra |
| --- | --- | --- |
| Annexe avec la chaîne recherchée | un seul bail, 54 observations, 7 pièces citées, mêmes bornes et références que le pilote ; vue et archive vérifiées | [2,3] → **[3,3]**, seuil atteint |
| Même situation, substitut fictif où la chaîne est absente | autre tentative sur une autre version Git ; mêmes bornes initiales pour ce terme, chaîne complète vérifiée | [2,3] → **[2,2]**, seuil hors d’atteinte |
| Seul terme demandé dans l’annexe sans correspondance | refus au contrôle M06, aucun aperçu rendu ni conclusion native ; pas de second bail | aucune : pas de reçu suffisant |

Dans les deux premiers cas, le dossier relu est fourni à M02 avec **trois offres déclarées de fixture**, un budget de deux unités dont une réservée. Le calcul d’Astra ne retient que la vérification de l’annexe : le seuil de l’autre libellé est déjà atteint et l’offre trop chère consommerait la réserve. Il certifie avant observation les deux résultats possibles en **une unité au maximum**. Le second contrôle lit seulement les octets **déjà fournis** de l’annexe fictive ; une substitution de même taille est refusée. Le calcul ne refait pas les 54 observations. Sa constatation est une annexe locale non revue, pas une modification de la preuve M06 déjà archivée. Ni l’offre ni le seuil ne donnent un droit de lecture.

## Un dossier suivant attend un résultat, pas un « fini »

Dans la même copie assemblée, sans les modules facultatifs M02/Astra, lancer :

```sh
python3 -B -S -m dev.m04.dossier_dependency
```

[Ce témoin](dossier_dependency.py) soumet deux demandes synthétiques de même projet, à sources disjointes. La seconde a la priorité 90, mais elle exige que la première (priorité 80) atteigne réellement le seuil sur `L06=REFUSÉ`. Le contrôleur ne consomme que ses résultats revus au SHA, pas un avis M02 ni le statut local de la première.

| Plan fixé avant exécution | Résultat revu | Le dossier suivant |
| --- | --- | --- |
| Plan ciblé initial, annexe non interrogée sur ce terme | indéterminé même si le contrôle racine est fini | retenu, aucune admission ni bail |
| Même commit Git, recherche de l’annexe incluse dans une **nouvelle** demande synthétique | seuil atteint, nouvel avis | admis une seule fois après la première |
| Annexe fictive qui ne contient pas la chaîne | seuil non atteint | retenu, aucune admission ni bail |

Trois magasins DEV créés séparément ; aucune relance du premier dossier pour l’amender. Les quarante-quatre tests du pilote n’incluent pas ces trois simulations supplémentaires. Un nouveau contrôle qu’Astra propose ne devient pas ici la preuve de déclenchement. La preuve naît seulement d’un périmètre défini avant le bail, d’une autre demande dans la fixture et de son résultat relu par la chaîne.

[Journal](DOSSIER.log) : tests ciblés et de régression, trois essais de service et trois cas de prérequis. Les empreintes de source, de demande et de résultat restent distinctes. Les tests comparent les références LF aux octets simulés et les empreintes des deux vues à l’avis de la bonne tentative. On ne déduit d’aucun de ces essais une permission de production, la qualification du moteur Hermes–Qwen ou un affichage sur iPhone.

**Prochain verrou réel :** le périmètre de sept pièces JARVIS a été identifié séparément à la version Git exacte. Le passage DEV n’accepte que des données de fixture. Une mission réelle exige toujours une identité et une sélection explicitement admises en lecture seule, un contrôle d’autorité au moment de lire, une chaîne réelle qualifiée et une revue indépendante de l’interprétation. Ne pas injecter un vrai dossier dans le faux contrôleur de test.
