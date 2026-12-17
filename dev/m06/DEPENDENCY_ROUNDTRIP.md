# M06 · Retrouver l’histoire d’une dépendance dans un autre processus

**Exercice DEV sans données réelles.** Dans le [tour précédent](DEPENDENCY_HISTORY.md), le lot et le lecteur vivaient dans le même processus de test. Ici un producteur exécute le lot M03, remet le reçu et **se termine**. La base rouverte et un dossier de preuves sont dans deux répertoires temporaires distincts. Un autre processus reçoit séparément l’empreinte attendue de ce dossier, puis vérifie la copie. Le Git, le cache et la base du producteur ont déjà disparu. Le lecteur ne voit ni clé, ni requête réseau, ni instance Oracle.

| Cas | Verdict observé après sortie du producteur |
| --- | --- |
| Deux prérequis établis avant la tâche cible | Les deux relations et les trois reçus concordent. |
| Le seuil du dernier prérequis n’est pas atteint | Pas d’admission, de bail ou de reçu de la cible. |
| Le dernier prérequis est indéterminé | Même retenue de la tâche, sans traiter l’inconnu comme un résultat négatif. |
| Les preuves existent, mais le lot a ignoré l’ordre préétabli | Refus `M06_HISTORY_ORDER`. |
| Empreinte de garde fournie différente | Refus avant lecture de la copie. |

[Terminal](dependency-roundtrip.log) : un producteur et un lecteur distincts, mêmes octets de copie avant et après lecture, aucune relance. La garde des preuves se fait ici par un fichier d’exercice borné et une empreinte gardée par le superviseur du test. Elle **n’est pas** un coffre réel, un mécanisme d’authentification, ni un exercice de panne disque. Les états de droits et d’effets externes sont simulés. Le rapprochement ne peut pas attribuer une preuve d’exécution réelle ou remettre le service en route.

## Exécuter

Reprendre la [composition M03/M06 du contrôle d’histoire](DEPENDENCY_HISTORY.md) puis ajouter le [fichier du nouveau pilote](dependency_roundtrip.py). [Empreintes des 30 fichiers](dependency-roundtrip-pins.json). Depuis la racine de cette composition :

```sh
python3 -B -S -m dev.m06.dependency_roundtrip
```

Pas d’argument utilisateur, pas de chemin de projet ou de permission à extraire depuis un document. Les deux sous-processus de vérification héritent seulement d’un environnement de test local. Le lanceur redonne les quatre cas contrôlés, pas un nombre supplémentaire de tests de production. Pour revenir en arrière, ne pas utiliser ce pilote. Aucun changement de données, de schéma ou de code de production.
