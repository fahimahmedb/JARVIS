# M02 — contre-épreuve indépendante de l'agrégation CPU

Date : 2026-12-16. Evidence-only, suite du reçu 5183cd5fc42f1daf8dbebf44b517b483197f1510.
Statut : `PASS_SCOPE_SYNTHETIC_CPU_AGGREGATION_REVERSAL` ; `FINDING_CPU_EFFICIENCY_ESTIMAND_UNSPECIFIED`. C2 STOP / NON_EXECUTED ; qualification effective UNKNOWN.

## Sujet
Main confirmé inchangé avant publication : 750e573d2d42a0fa229253eb722f3e03333820ee.
PR5 proposition prospective, commit bff2ee0cd8ada57276f949162111e1b838d908d3, fichier docs/oracle/M02_INTELLIGENCE_CAMPAGNE.md, blob 4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10, ligne 70. Le gain CPU-s >=15 % et sa borne basse positive sont des critères de la voie non-infériorité B0 ; la formulation ne fixe pas explicitement si la réduction désigne la moyenne des ratios par mission ou le ratio des coûts totaux. Les deux estimands sont distincts et peuvent inverser la décision. Le budget complet par mission et les mesures de ressources sont déjà prescrits ; aucun nouveau harnais n'est nécessaire.

## Exécution locale synthétique
CPython 3.13.5, scratch isolé, sans réseau. Aucun appel de modèle, aucun corpus réel, oracle ou holdout, runtime, Oracle, Quant, C2 ou lot masqué.

```python
import random
from statistics import mean
pairs=[(10,5)]*216+[(1000,1200)]*24
n=len(pairs)
macro=mean(1-c/b for b,c in pairs)
pooled=1-sum(c for b,c in pairs)/sum(b for b,c in pairs)
rng=random.Random(38491)
boot=[]
for i in range(10000):
    draw=rng.choices(pairs,k=n)
    boot.append((mean(1-c/b for b,c in draw),1-sum(c for b,c in draw)/sum(b for b,c in draw)))
lo_macro=sorted(x[0] for x in boot)[249]
lo_pooled=sorted(x[1] for x in boot)[249]
hi_pooled=sorted(x[1] for x in boot)[9749]
print(f'n={n} total reference={sum(b for b,c in pairs)} candidate={sum(c for b,c in pairs)}')
print(f'macro={100*macro:.6f}% pooled={100*pooled:.6f}%')
print(f'unstratified bootstrap diagnostic macro lower={100*lo_macro:.6f}% pooled [{100*lo_pooled:.6f}%, {100*hi_pooled:.6f}%]')
assert macro>=.15 and lo_macro>0 and pooled<0 and hi_pooled<0
assert mean(1-c/b for b,c in pairs[:216])==.5 and abs(mean(1-c/b for b,c in pairs[216:])+.2)<1e-12
print('PASS 2/2; fixed-strata diagnostic degenerates to points; not inference on real workloads')
```

Sortie observée, exit 0 :
```
n=240 total reference=26160 candidate=29880
macro=43.000000% pooled=-14.220183%
unstratified bootstrap diagnostic macro lower=40.083333% pooled [-16.001109%, -10.869565%]
PASS 2/2; fixed-strata diagnostic degenerates to points; not inference on real workloads
```

Les valeurs sont fabriquées, pas des mesures de performance. Hypothèses : qualité identique, mêmes plafonds admis, aucune violation critique. L'exemple montre une inversion de décision sur le seul critère CPU. Le bootstrap non stratifié est un diagnostic de sensibilité, pas le bootstrap stratifié prescrit pour la qualification ; avec valeurs identiques à l'intérieur des deux strates synthétiques et tailles fixes, le rééchantillonnage stratifié est dégénéré par construction. Aucun IC scientifique sur charge réelle ni PASS de mécanisme revendiqué.

## Décision proposée
Avant gel QA, préciser estimand primaire, pondérations de la charge représentative, règle des dénominateurs nuls et intervalles appariés par mission/famille. Pour une revendication d'économie de capacité cumulée, le ratio des sommes est pertinent ; pour une revendication de gain relatif moyen par mission, la moyenne des ratios est pertinente. Publier les deux séparément quand calculables et ne pas les substituer. Aucun seuil ni métrique historique modifiés. `PARK_PROTOCOL_CHANGE_PENDING_DISTINCT_REVIEW` ; en cas d'estimand non gelé, verdict d'efficacité concerné UNKNOWN. Aucune activation, promotion, modification ETAT, permission ou dépense. Aucun changement de code produit.
