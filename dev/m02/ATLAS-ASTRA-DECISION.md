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
ou performance modèle n’est déduit. Comparaison NOVA fournie pour score indépendant M06 ; le reçu initial
conserve le statut préalable à ce score.

**Décision corrigée : rejeter V1 (`astra`) comme stratégie par défaut.**
Un TEST inédit peut réellement contredire une preuve d’usage. Le mode
`astra_guarded` traite d’abord ce risque et ne saute une pièce que si ses
octets épinglés et sa catégorie concordent avec ceux du dossier déjà lu.
Il maintient la réserve si la contradiction est établie ; si le budget ne
permet pas de contrôler une contradiction potentielle, il refuse de
publier un éclaircissement. Aucun déploiement. Le classement ne tranche qu’un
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

## Contre-épreuve après contrôle M04 : la V1 n’est pas adoptable

Un TEST indépendant contradictoire précède une preuve d’usage positive.
V1 ignore le TEST : elle publie **3 réserves à tort**, au lieu de **4**.
La référence ouvre 2 pièces. Le mode corrigé ouvre le TEST en premier,
maintient 4 réserves et ne dépense pas le budget pour la seconde pièce,
qui ne pourrait pas réconcilier ce désaccord. Une copie **byte-for-byte**
prouvée est évitée (1 lecture contre 2) ; un alias différent sans
provenance attestée n’est pas écarté et coûte 2 lectures. Faute de budget,
un doute non vérifié bloque une recommandation qui lèverait une réserve.
Les premiers résultats et l’absence de preuve de gain en conditions
réelles restent inchangés. [Reçu du contrôleur](../../evidence/dot/m02-atlas-20261217/counterexamples-controller.json).

La même contre-épreuve a aussi été exécutée dans le vrai Hermes, fournisseur
identique simulé : 9/9 réponses transmises ; une erreur métier critique
délibérément conservée, dans la V1. Le contrôleur ne pouvait pas déduire
l’existence du TEST qu’on ne lui avait pas remis : c’est bien la stratégie
de sélection, non la syntaxe du modèle, qui a créé l’erreur. Parmi les 3
cas corrigés, aucune erreur critique observée : 4 lectures contre 6, mais
seulement parce qu’un vrai doublon et une contradiction suffisante sont
identifiés. Avec un alias non prouvé, aucun gain. [Trace native](../../evidence/dot/m02-atlas-20261217/counterexamples-native.json).
`--contradiction-tests` reproduit le test.

M06 rapporte séparément pour **V1 et NOVA seulement** : deux lectures au
lieu de quatre, décisions égales et zéro divergence critique sur ces deux
cas. Cet attendu indépendant ne blanchit pas la V1 sur la contre-épreuve
et ne constitue pas un score V2. Pas d’amélioration de justesse, de
latence réelle, de coût ou d’apprentissage humain démontrée.

## TERNE : second jeu indépendant, V2 hors modèle

Les [entrées TERNE](https://github.com/fahimahmedb/JARVIS/blob/c100e4a019c855ec418f969ff59517afc438e892/dev/m06/holdout/terne-unseen-inputs.synthetic.json)
et l'oracle ont été définis et épinglés par M06 ; le sélecteur V2 n'a pas
changé. Le reçu distingue explicitement le résultat d'exécution et le
score indépendant, attendu au moment du gel. Lande : 3 réserves des deux
côtés, 1 lecture au lieu de 2. Anse : 4 des deux côtés, 1 au lieu de 2.
Col : 4 des deux côtés, 1 des deux côtés, réserve intacte. Aucune
autorité, aucun appel de modèle, aucun délai réel qualifié. [Reçu du contrôleur](../../evidence/dot/m02-atlas-20261217/terne-v2-controller.json).

```sh
python -B -m dev.m02.m02_terne_holdout_dev terne-unseen-inputs.synthetic.json astra-information.source
```
