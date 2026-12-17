# M06 · Une demande réservée avant son bail n’a pas de reçu à réutiliser

Le [garde M03](https://github.com/fahimahmedb/JARVIS/blob/140a8675c4dabe33fc54e55e479613f9bb9f902d/evidence/dot/m03-preclaim-20261217/README.md) inscrit le catalogue et le contrat de demande dès l’admission. Un arrêt avant le bail laisse une demande réservée, pas un résultat. Ce contrôle M06 vérifie la conséquence **sur deux snapshots synthétiques** :

- on interrompt un lot au callsite qui appelle le cycle, après son admission atomique. Sa copie contient la demande et les deux inscriptions, mais **aucun bail et aucun reçu** ;
- un lot jetable **distinct** exécute la même demande, avec le même identifiant de tâche et un bail propre. Sa copie complète correspond à la preuve conservée hors de cette copie ;
- cette preuve complète ne rend pas la copie antérieure vérifiée. Modifier un seul des deux reçus d’enrôlement sur une copie de test fait échouer le rapprochement, même si SQLite reste intègre ;
- le [contrôle d’époque externe](CUSTODY_EPOCH.md) fonctionne sur ce nouveau reçu : STOP puis RESUME hors copie invalide encore l’ancienne référence.

**Quatre méthodes réussies**, [terminal](preclaim-custody.log), [32 fichiers épinglés](preclaim-custody-pins.json). Le code de test interrompt l’appel dans le même processus pour observer les copies. Le vrai arrêt de processus est vérifié séparément par M03, dont cette recette reprend le contrôleur **inchangé**. Les deux états ne se superposent jamais sur une base d’origine et aucun reçu n’a été généré pour l’essai interrompu.

## Exercice reproductible

Dans une copie isolée du [candidat M03 au commit 140a8675](https://github.com/fahimahmedb/JARVIS/tree/140a8675c4dabe33fc54e55e479613f9bb9f902d), ajouter `jarvis/m06_archive.py` et les trois fichiers M06 aux mêmes chemins : `dev/m06/epoch_custody.py`, `dev/m06/check_epoch_custody.py` et `dev/m06/check_preclaim_custody.py`.

```sh
python3 -B -S -m unittest -v dev.m06.check_preclaim_custody
```

Pas de rattrapage du premier lot, pas de nouveau droit, pas de reprise ou de déploiement. Une tâche encore réservée doit être rapprochée par une autorité admise et indépendante de la copie avant toute suite en réel. R09 PARK, C2 STOP. Retour arrière : ne pas adopter les fichiers supplémentaires.
