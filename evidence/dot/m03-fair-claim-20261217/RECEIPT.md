# M03 · Ne prendre que le bail attendu, sans contourner la priorité

17 décembre 2026 · **DEV synthétique : 7/7.** Correctif proposé, pas de déploiement.

Le [préflight profilé](https://github.com/fahimahmedb/JARVIS/blob/058f2b344857be9ded57d5059ff4d437d421a847/evidence/dot/m03-preclaim-profile-20261217/RECEIPT.md) vérifie que la tâche préparée est encore en attente, mais ce contrôle précède la transaction de sélection. Avec deux tâches du même projet, l’ancien sélecteur peut ensuite prendre l’autre tâche. La garde D04 refuse à juste titre ce bail inattendu, **après** avoir fait acquérir et bloquer la mauvaise ligne. Dans la copie testée, c’était un vrai coût d’ordonnancement, pas un effet externe.

| Situation | Résultat dans le candidat |
|---|---|
| Une autre tâche de même projet a priorité | Le D04 est différé sans nouvelle acquisition ni mutation. La tâche indépendante garde sa priorité locale et aboutit. Quand le D04 devient le prochain travail admissible, le même plan encore valide peut être tenté : un seul bail, aucun `finish` dans le témoin. |
| Un autre bail expirable deviendrait le prochain | Le contrôle refuse la prise et la transaction annule aussi les mises à jour temporaires d’expiration. Aucun faux événement de reprise. |
| Un second Store prend la bonne tâche après le contrôle de disponibilité | Le premier Store ne prend pas l’autre tâche. Le cliché observé immédiatement après le deuxième Store reste intact. Pas de second bail sur la tâche préparée ni de blocage sur l’autre. |
| Le plan est le prochain et un STOP arrive avant sélection | STOP reste prioritaire : aucune nouvelle acquisition. Sans STOP, le nominal lie exactement le bail sélectionné, sans crédit final. |

[RED](RED.log) : trois échecs ciblés sur cinq, zéro erreur, 0,603 s. [GREEN](GREEN.log) : sept sur sept, zéro erreur ni omission, 0,665 s. Cinq nouveaux cas et deux méthodes existantes (priorité du modèle et isolement STOP). Aucun transfert du statut « réussi » des assemblages antérieurs.

## Propriété de la correction

[Diff](proposal.patch) : le sélecteur **ne force pas** l’identifiant préparé. Il conserve son ordre habituel et compare dans la transaction l’identifiant qui serait sélectionné à celui que le contrôleur a préparé. Si la sélection a changé, il retourne `DEFERRED_DOCUMENT_PLAN_NOT_NEXT` après annulation ; l’appelant doit replanifier ou effectuer le travail indépendant dans son propre parcours, pas répéter ce cycle immédiatement. Si la sélection concorde, l’acquisition unique est celle du Store existant. Le contrôleur ne peut pas donner un nouvel objectif au modèle ou élargir le projet par ce choix. Le point d’entrée proposé est un témoin D04 profilé, non le démarrage de la file réelle.

La qualification est locale et synthétique : Git et SQLite, deux connexions indépendantes à la base de la fixture pour le scénario de concurrence, sans service ni observation documentaire native. Le prochain lot demande une preuve d’autorité et de version authentifiée sur **le même** bail, l’approbation de citation M06 liée à l’empreinte profilée et un chemin de persistance/clôture réellement utilisé. Sans ces conditions, le seul résultat sûr reste différer ou bloquer, jamais rejouer un effet incertain. Aucun STOP, main, compte, rôle opérationnel ni droit modifié.

## Reproduction bornée

[Tests exacts](test_document_fair_claim.py.txt), [pilote](run.py.txt), [sommes](SHA256SUMS). Python 3.12.16, SQLite 3.55.0 sérialisé, Git 2.56.1, DEV cloud, aucune installation. Les quatorze blobs de chaque phase (dont le témoin) ont été rehashés après exécution. Six occurrences des chemins temporaires masquées dans le seul journal rouge ; empreinte brute `b245d412b988665a6aaaa9c21395bbb84c1cd21545f7364ea9b9bdebd9c52fce`. Dossiers de test nettoyés.

1. Copier ce dossier et vérifier `sha256sum -c SHA256SUMS`. Reconstituer sous `base/` les treize fichiers de [pins.json](pins.json) depuis la [capsule](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source) et la [chaîne de propositions et d’entrées](ASSEMBLY.md), en vérifiant les postimages à chaque étape. Ne pas appliquer ces pièces à `main`.
2. Dans cette copie jetable, copier les deux fichiers texte sous `run.py` et `test_document_fair_claim.py`. Archiver les sorties fournies.
3. `python3 -I -S -B run.py` vérifie les empreintes, reproduit les trois échecs attendus puis vérifie la [postimage finale](postimages.json) sur une seconde copie locale. Aucun accès Oracle, Mac, modèle, réseau, projet réel ou activation.
