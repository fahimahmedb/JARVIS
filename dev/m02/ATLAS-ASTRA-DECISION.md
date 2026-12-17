# L06 DEV : décider quoi lire puis transmettre le résultat à Hermes

Même dossier et mêmes offres pour les deux stratégies, plafond de 2 lectures
supplémentaires, même fournisseur **simulé** et vrai Hermes épinglé
`750c82d8c6ea29fe0d431cd71d4baef86692eb64`. Le modèle simulé ne reçoit que
l’état des critères après le choix du contrôleur et répond avec les références
de sa propre consultation. M04 refuse la publication si la sélection, le
compte ou la portée ne concordent pas. La décision finale ne donne aucun droit.

| Cas | Référence → Astra : lectures | Réserves finales (référence / Astra) |
|---|---:|---:|
| Atlas : usage distinct dans le pilote | 2 → 1 | 3 / 3 ; avant 4 |
| Atlas : copies d’un même test | 2 → 0 | 4 / 4 |
| NOVA Rivage inédit | 2 → 1 | 2 / 2 ; avant 3 |
| NOVA Matin inédit : usage hors environnement | 2 → 1 | 3 / 3 |

8/8 trajectoires normales transmises par le vrai Hermes (2 échanges et 1
appel d’outil par trajectoire), aucune fausse clôture observée, candidat
périmé injecté et bloqué. Sur les cas réussis, hors première initialisation
de 3,16 s, politique + passage Hermes simulé : environ 53–59 ms sur le cloud.
L'ordre de test peut réchauffer le processus ; aucun gain de délai Qwen/Oracle
ou performance modèle n’est déduit. Comparaison NOVA fournie et scorée
séparément par M06 ; le reçu initial conserve le statut préalable au score.

**Décision : candidat à adopter en DEV pour prioriser une preuve d’usage
admissible, pas à activer ni à généraliser.** Le classement ne tranche qu’un
critère ciblé : ne pas déduire qu'un TEST ignoré serait sans conséquence sur
toute autre décision, ni qu'une observation épinglée suffit à authentifier
son auteur. Avant usage réel, vérifier le vrai fournisseur et disposer d’un
contrat de durée séparé du bail de 30 s : le premier POST natif déjà
mesuré sur Oracle a pris environ 147 s. Aucun outil documentaire Oracle
autorisé par le canari, C1 documentaire et C2 restent distincts.

Référence / rollback : sélectionner explicitement le mode `fixed`. Même
entrée avant/après le candidat : mêmes octets admis et mêmes observations.
Blob altéré, sujet non autorisé et STOP avant/après observation refusés
sans remise. [Trajectoires](../../evidence/dot/m02-atlas-20261217/paired-native-dev.json)
et [échecs d’assemblage](../../evidence/dot/m02-atlas-20261217/setup-failures.txt)
non supprimés. 6 tests de décision/rollback passés.

```sh
python -B -m dev.m02.m02_atlas_hermes_decision --astra astra-information.source \
  --holdout nova-unseen-inputs.synthetic.json \
  --hermes-src "$HERMES_PINNED_CHECKOUT" --private-work-dir "$PRIVATE_SCRATCH"
python -B -m dev.m02.test_atlas_guards astra-information.source
```

Sans `--hermes-src`, le même harnais s’arrête au contrôleur. Besoin du
module Astra exact (blob `1427f314f6e9a252d89c5e34ab61c243d893ce49`) et,
pour les cas NOVA, de la [fixture M06](https://github.com/fahimahmedb/JARVIS/blob/6e8dcb89fa33b9a73c076019ccbc078173cb2773/dev/m06/holdout/nova-unseen-inputs.synthetic.json).
