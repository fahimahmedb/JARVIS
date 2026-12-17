# M02 · Poursuivre la comparaison documentaire sans relire les doublons

L’[export M03](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/terminal.json), issu du pilote qui a raccordé M03, M04, M06 et M05, laisse une seule question de comptage utile : **`alpha` apparaît-il dans `brief.txt` ?** Les deux autres fichiers ont les mêmes octets. Vérifier `evidence/b.txt` de nouveau pour `gamma` ou `delta` ne peut pas faire bouger le résultat. `proof` a déjà deux contenus correspondants ; cela ne prouve pas une conclusion métier.

Le [consommateur M02](../../../tools/m02_d04_next_observation.py) utilise l’export épinglé, retrouve les groupes de contenus à partir des références déjà fournies, et recalcule ce qui peut changer le verdict. Sur cet export il propose **un seul contrôle**. S’il manque l’identité d’un contenu ou que la preuve contredit le verdict, il ne propose pas de lecture au hasard. Aucun `next_check` rédigé par le producteur n’est pris pour un ordre.

## Résultat effectué sur la fixture exacte

| Expression | Résultat M02 |
|---|---|
| `alpha` | Avant : 1 à 2 contenus. Le seul contrôle sur les 80 octets exacts de `brief.txt` donne zéro ligne correspondante. Après : **1 sur le seuil de 2**, donc sous le seuil sur cette sélection. |
| `gamma` et `delta` | Aucun nouveau calcul de contenu : la copie non interrogée est déjà représentée par le fichier vérifié. |
| `proof` | Seuil de comptage déjà atteint ; aucun nouveau contrôle de comptage. Le sens des passages reste à lire et à vérifier. |

Le résultat sur `alpha` est une **observation locale DEV**, [relue séparément par M04](https://github.com/fahimahmedb/JARVIS/blob/0aa4a0ac126fe08a767508fb2ff368b5562ac0b2/dev/m04/M02-CROSS-CHECK.md), pas un ajout au reçu M06, ni du contenu modifié, ni la clôture d’une mission. Les octets de `brief.txt` ont été reconstruits à partir des seules constantes de la [fixture M03 épinglée](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/tools/m03_document_cycle_dev.py), sans exécuter son scénario ni refaire les autres lectures. Leur blob et leur SHA-256 correspondent à l’export. La recherche littérale réutilise le [lecteur borné existant](../../../jarvis/memory.py), blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.

## Reproduire sur la branche M02

Enregistrer **les octets exacts** de l’export et de la fixture M03 depuis les liens épinglés ci-dessus dans un dossier de travail DEV. L’empreinte de confiance vient de l’export vérifié à ce commit ; ne pas calculer l’empreinte d’un fichier inconnu pour se l’autoriser.

```sh
python3 -S -B tools/m02_d04_next_observation.py --texte \
  --expected-sha256 2c3c0960e7eadf148be9187f9eb0bd24c5661aeb2c932c11bea6c6b0a82369be \
  < terminal.json
python3 -I -S -B tests/m02_d04_published_report.py terminal.json m03_document_cycle_dev.py
python3 -I -S -B tests/test_m02_d04_next_observation.py
```

Le premier appel fournit le prochain contrôle, sans ouvrir de document. Ajouter `--query alpha` pour filtrer ou retirer `--texte` pour obtenir le JSON. Le second fournit les octets de la seule fixture à `observe_supplied` et mesure la correspondance, sans rendre de texte de document. Le troisième vérifie 12 cas ciblés, dont une comparaison exhaustive des bornes avec un oracle par complétions sur trois contenus, refus d’un reçu croisé et refus d’octets différents. [Journal et empreintes des fichiers exercés](../../../evidence/dot/m02-service-20261217/d04-next-observation.txt).

**Remise M03/M04** : le JSON `D04_OFFLINE_ADVICE_ONLY` est un conseil, jamais un message au répartiteur. L’observation locale est disponible pour une revue M04/M06 ultérieure ; le premier prérequis d’un parcours réel reste un reçu contemporain dans un contrôleur admis, avec identité, STOP et périmètre revérifiés. Aucun accès Oracle, aucune inférence, aucune activation et aucun rejeu de la mission.

Voir aussi [l'arbitrage Astra avec réserve et poursuite conditionnelle](ARBITRAGE_ASTRA_D04_DEV.md), qui distingue le choix de l'observation de la preuve qu'elle permettra de conclure.
