# M06 · Une autorité rouverte ne rend pas un ancien reçu actuel

**Cas traité.** Une copie SQLite et son reçu sont intacts. En dehors de la copie, le projet a été arrêté puis remis en service, ou le droit a été retiré puis accordé à nouveau. Le contrôle ne doit pas assimiler « autorisé maintenant » à « même autorité et même période qu’auparavant ». [L’adaptateur DEV](epoch_custody.py) refuse un changement de période de contrôle, en plus du contrôle existant des preuves.

## Fonctionnement

Au moment où le contrôleur d’origine remet la référence, l’appelant habilité retient séparément un enregistrement canonique et son empreinte : identité authentifiée du gardien, référence d’archive et trois compteurs monotones (STOP global, STOP projet et changement d’autorité). Comme auparavant, ni le pin, ni l’identité du gardien, ni les compteurs ne doivent être fournis par la copie. Ils ne constituent pas une autorisation à eux seuls.

```python
from dev.m06.epoch_custody import scope_to_epoch
from jarvis.m06_archive import compare_quarantined_copy

current = scope_to_epoch(
    project=project, task_id=task_id, sealed_record=retained_bytes,
    expected_sha256=independently_held_digest, observe=read_live_custodian
)
verdict = compare_quarantined_copy(
    quarantined_store, project=project, task_id=task_id, current=current
)
```

`read_live_custodian(custodian, project, task_id)` renvoie une observation scoped à chaque invocation. Elle inclut les compteurs actuels, l’état STOP effectif, le droit de lecture, la quarantaine, l’ancien bail invalidé et l’état des effets postérieurs. Incohérence, ancien compteur, autre gardien ou effet inconnu : refus. Un STOP applicable, même suivi d’une reprise explicite, change le compteur ; un STOP d’un autre projet ne change pas la période de ce projet. Une autorité réattribuée ne peut pas apposer simplement de nouveaux compteurs sur l’ancien enregistrement. Une adoption future exige un acte de réconciliation séparément autorisé. Aucune reprise ne découle d’un ancien reçu.

## Preuves DEV

Le [test](check_epoch_custody.py) utilise deux bases SQLite distinctes : copie d’une tentative réellement exercée par M03, et journal **fictif** de contrôle dans une autre base. Le dépôt et le cache d’origine sont supprimés avant le contrôle. Les requêtes relisent le journal fictif hors copie, y compris les mutations effectuées pendant le rapprochement. **Neuf méthodes réussies**, [terminal](custody-epoch.log) :
- mêmes périodes et même gardien : concordance de l’archive seulement ;
- STOP puis RESUME global ou du projet dans le journal externe : refus, **copie identique** ;
- même droit apparent après une révocation ou gardien différent : refus ;
- événement d’un autre projet : la preuve de ce projet demeure comparable.

Dans une copie isolée du [candidat M03 au commit 372bf191](https://github.com/fahimahmedb/JARVIS/tree/372bf191360f171703d4cae08b22d6dcaf26e5cf), ajouter [le lecteur d’archive M06](../../jarvis/m06_archive.py), `dev/m06/epoch_custody.py` et `dev/m06/check_epoch_custody.py`, aux mêmes chemins. [27 objets vérifiés](custody-epoch-pins.json).

```sh
python3 -B -S -m unittest -v dev.m06.check_epoch_custody
```

Ce journal est une fixture, **pas** le futur service de garde. Les deux fichiers sont temporaires sur le même support physique. Aucune preuve de persistance sur machine, de signature ou de refus d’un accès réel, aucun nouveau droit, aucun runtime ou Oracle. R09 PARK, C2 STOP. Retour arrière : ne pas adopter les fichiers supplémentaires.
