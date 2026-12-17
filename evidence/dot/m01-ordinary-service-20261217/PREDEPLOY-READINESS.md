# M01 · contrôle initial avant installation du worker ordinaire

**Oracle, 17 décembre 2026 à 11:43:27 UTC.** Lecture bornée depuis le connecteur d’origine non administrateur, identité vérifiée. Aucune commande privilégiée, installation, écriture, activation ou interaction avec Quant. La première [preuve DEV](./RECEIPT.md) précède ce contrôle hôte.

| Précondition observée | Résultat |
| --- | --- |
| Python | `3.12.3-0ubuntu2.1`, compatible avec le paquet |
| systemd | `255.4-1ubuntu8.18`, compatible avec le paquet |
| Nom du compte dédié | Absent d’après la résolution locale du compte |
| `jarvis-ordinary.service`, `jarvis-ordinary-init.service`, `jarvis-ordinary.timer` | `LoadState=not-found`, `ActiveState=inactive` pour les trois |
| Répertoire d’état dédié | Absent ou non visible depuis la lecture non administrateur ; aucun lien symbolique visible |
| Espace disponible relevé sur `/var/lib` | 39 670 689 792 octets ; observation à titre indicatif, pas une réservation |

Le [paquet binaire exact](https://github.com/fahimahmedb/JARVIS/blob/0565970f7ff9b5c66a89dc097292df7e39b33111/deploy/ordinary/dist/jarvis-ordinary_0.1.0-1_all.deb) (blob `c29c3918c4c56ccebe13f861d138e01f699d2de9`) et la [commande unique de mise en service initiale](https://github.com/fahimahmedb/JARVIS/blob/0565970f7ff9b5c66a89dc097292df7e39b33111/deploy/ordinary/README.md#une-seule-mise-en-service-initiale) sont prêts. Ne pas exécuter cette installation pour l’instant : [aucune entrée ordinaire persistante n’est encore admise](REAL-DOCUMENT-BOUNDARY.md). Le connecteur de lecture n’a gagné aucun droit. Le paquet n’a pas été transféré sur l’hôte et ne s’est pas installé depuis GitHub.

**Après installation :** l’installateur lance une vérification locale bornée puis active le minuteur. Attendre la preuve du résultat local et vérifier que le minuteur est actif ; ni la seule disponibilité Oracle, ni le retour d’une commande ne valent une preuve de reprise JARVIS. Aucun diagnostic C1/C2 n’est inclus.
