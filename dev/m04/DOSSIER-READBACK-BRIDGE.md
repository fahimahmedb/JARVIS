# Consommer une remise documentaire M03 sans rejouer la lecture

Le contrôleur autorisé peut passer son objet M03 `Delivery` et les pins déjà connus à `historical_readback_brief`. Le résultat est exactement le [format de brief historique](DOCUMENTARY-MISSION.md), pas un état de mission live ni un reçu de succès. Le module appelle l’API de relecture et encadre le calcul d’une observation de l’état avant et après. Il refuse un autre identifiant, une autre tentative, un autre plan ou une autre empreinte. Il ne consulte pas les sources, ne démarre pas une tâche et ne déplace aucun résultat.

```python
from dev.m04.dossier_readback_bridge import HistoricalReadback, historical_readback_brief

binding = HistoricalReadback(request_id, attempt, plan_pin, delivery_pin, report_pin)
view = historical_readback_brief(already_authorized_delivery, binding, ["documents", "tests", "actuel"])
```

**Réellement testé en DEV** avec le producteur M03 [338e9d1](https://github.com/fahimahmedb/JARVIS/blob/338e9d1ac442a863deaa3ffd09fd482c82ce52ef/dev/m03/DOSSIER-DELIVERY.md), sur sept pièces générées dans le cloud. Le vrai producteur a conservé son reçu en SQLite. Après suppression de l’archive synthétique, le raccord a donné **7 documents, 7 références** sans deuxième tentative et un refus de conclure sur les tests sans note source. Les cas changement de pin/identifiant/tentative, STOP actif et STOP puis RESUME entre lecture du reçu et retour ont tous refusé le brief. **4/4 nouveaux cas ; 27/27 avec le reste de la reprise M04.**

Ce n’est pas un interverrouillage atomique entre le retour du brief et une publication ultérieure. Le composant qui publie doit vérifier sa propre autorisation, son état STOP et l’actualité de son contexte ; ne jamais déployer ce raccord comme un nouveau chemin réseau permissif. Aucun vrai `Delivery.readback()` pour le L06 réel : son reçu expurgé historique est une entrée différente et reste traité par le chemin [fichier pin seul](DOCUMENTARY-MISSION.md). Aucun Qwen, Oracle, envoi iPhone ou service installé.
