# Brief documentaire M04 : cinq réponses sur le Lot 06, sans réouvrir les pièces

**Nouveau :** une commande retourne ensemble le périmètre prévu, le test archivé, ce que les pièces ne démontrent pas, le comptage et la limite d’actualité. [Voir le JSON obtenu](evidence/l06-documentary-brief.json). Le document utilisateur n’inclut aucun identifiant de tâche, adresse, chemin, empreinte, ni jeton de citation. Les renvois R01/R02/R03 désignent seulement des rubriques éditoriales et ne sont pas des autorisations.

- **Lot 06 historique :** [reçu M03/M06 du comptage](https://github.com/fahimahmedb/JARVIS/blob/ec2c11fc890ce5876ba882a8d6c22b2916c5426c/dev/m03/evidence/l06-manual-real-report.redacted.json) et [note métier déjà relue](https://github.com/fahimahmedb/JARVIS/blob/6cacc5a2b7dee914cb9aca1b2e46edb518f4d417/dev/m04/plans/L06-lecture-sourcee.md). La CLI donne **7 documents, 18 références**, cinq outils prévus, cinq tests archivés et **un seul journal cité**, sans déduire une activation passée ou le fonctionnement actuel. Ce n’est pas un nouveau contrôle de sept pièces.
- **Autre contrat, autre preuve :** [vrai readback technique M03 sur un dossier synthétique](https://github.com/fahimahmedb/JARVIS/blob/5f1c2e2c4a89887f8044738a18e732875d4968d8/dev/m03/fixtures/historical-readback.synthetic.json). La CLI accepte son enveloppe distincte et vérifie le pin du plan, le pin du rapport, le pin de la livraison, la demande et le numéro de tentative à partir d’attentes indépendantes. Elle donne **7 documents, 7 références**, mais indique qu’elle ne peut rien affirmer sur les tests sans note source. Aucun readback M03 durable de la mission L06 réelle n’est revendiqué.
- **Tests exécutés :** 7/7, zéro cas ignoré. Titulaire M06 : rejeu indépendant 7/7 sur les blobs publics du dépôt privé. Un reçu édité puis re-haché, un autre identifiant, une autre tentative, un mauvais pin ou un ajout de note hors dossier n’engendre aucune projection.

## Rejouer le même brief

Avec les deux copies exactes susmentionnées déjà autorisées dans un répertoire privé :

```sh
python3 -B -m dev.m04.documentary_mission \
  --receipt l06-derived-input.json \
  --report-pin 90a9f2b1723c04f68fb48cb9ba71476b0bcfa94d2919e430b11ff8e37808fe17 \
  --note l06-derived-note.md documents perimetre tests activation actuel
```

Le module ne prend ni chemin de pièce originale, ni URL à consulter, ni identifiant de file capable d’opérer sur le service. Le cas durable s’alimente par export expurgé déjà détenu ; il n’ouvre pas la base M03. Les réponses sont éditoriales et structurées, pas du texte inféré par Qwen. La présentation est prête à être consommée en DEV ; aucune interface native iPhone, admission du projet réel, nouvelle inférence ou exécution en production n’est revendiquée.
