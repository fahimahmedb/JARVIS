# M02 — contre-épreuve prospective des critères de sélection utiles

Date : 2026-12-16. Branche evidence-only, sans changement de code ni de seuil.
Statut : `PASS_SCOPE_SYNTHETIC_TRADEOFF_COUNTEREXAMPLES` ; `FINDING_CPU_GAIN_DOES_NOT_ESTABLISH_HUMAN_VALUE` ; `FINDING_AGGREGATE_GAIN_DOES_NOT_ESTABLISH_FAMILY_NONREGRESSION`. Qualification effective UNKNOWN ; C2 STOP / NON_EXECUTED.

## Sujet et déduplication
- Main lu : 750e573d2d42a0fa229253eb722f3e03333820ee.
- docs/oracle/m02/04_STRATEGIE_TESTS.md, blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0 (TI02, TI07, TI08, axes séparés).
- Proposition prospective PR5, commit bff2ee0cd8ada57276f949162111e1b838d908d3, docs/oracle/M02_INTELLIGENCE_CAMPAGNE.md blob 4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10, ligne 70 (acceptation de mécanisme B0), lignes 68/98–101 (mesures et qualification distincte).
- Reçu antérieur 27d60dcce2c0a4f4afa96545ba00e8e82084d222 blob d36f6f66bd82b0d14b9e9aa122209e7272707afb : Wilson, CP, indépendance des seeds et puissance déjà contrôlés, non rejoués comme lot. La proposition inclut déjà timeouts, échecs et exclusions externes, qui ne sont pas un nouveau finding.
- Branche dédiée absente à la recherche avant création ; ancien fil UNKNOWN. Aucun changement de source ou d'état partagé ; seulement ce reçu.

## Tests exécutés, fixture locale indépendante
CPython 3.13.5, SciPy 1.17.0, scratch local sans réseau. Aucun appel de modèle, aucun corpus réel, oracle ou holdout, aucun runtime, Oracle, Quant, C2 ou lot masqué.

```python
from scipy.stats import beta
from statistics import mean
def lower(d):
    n=len(d); w=d.count(1); l=d.count(-1)
    a=0 if w==0 else beta.ppf(.025,w,n-w+1)
    b=1 if l==n else beta.ppf(.975,l+1,n-l)
    return (w-l)/n,a-b
a=[0]*240
q,L=lower(a)
cpu=[1-(78+i%5)/100 for i in range(len(a))]
assert q==0 and L>=-.02 and mean(cpu)>=.15 and min(cpu)>0
print(f'A: n={len(a)} delta={q*100:.6f} lower={L*100:.6f} CPU mean={mean(cpu)*100:.6f} min={min(cpu)*100:.6f} human extra minutes={11*len(a)}')
families=[[(0,1)]*14+[(1,1)]*86 for _ in range(5)]+[[(1,0)]*10+[(1,1)]*90]
diffs=[[c-b for b,c in f] for f in families]; d=[x for f in diffs for x in f]
q,L=lower(d)
assert q>=.05 and L>0 and mean(diffs[-1])==-.1
print(f'B: n={len(d)} discordances={d.count(1)}/{d.count(-1)} delta={q*100:.6f} lower={L*100:.6f} strata={[round(mean(f)*100,6) for f in diffs]}')
print('PASS 2/2')
```

Sortie observée, exit 0 :
```
A: n=240 delta=0.000000 lower=-1.525281 CPU mean=20.000000 min=18.000000 human extra minutes=2640
B: n=600 discordances=70/10 delta=10.000000 lower=6.164904 strata=[14.0, 14.0, 14.0, 14.0, 14.0, -10.0]
PASS 2/2
```

A : qualité binaire identique, 240 missions fictives indépendantes, 100 CPU-s de référence par mission, 78–82 CPU-s candidat. La réduction minimale de chaque paire est 18 %, donc toute moyenne de rééchantillonnage de ces réductions reste positive (argument analytique, bootstrap non exécuté). Hypothèses du contre-exemple : même enveloppe admise et intervention humaine prévue autorisée identiquement dans les deux conditions, aucune critique, wall/p95 admis. Temps humain actif observé fictif 1 min contre 12 min par mission, soit +2640 min (+44 h). Le critère numérique de non-infériorité et d'efficacité CPU peut passer, sans établir une réduction de charge OWNER.

B : six familles de 100 missions fictives chacune, 70 discordances favorables (14 dans chacune des cinq premières), 10 défavorables (dans la sixième). Le gain agrégé B0 et sa borne conservative non ajustée satisfont les seuils numériques, alors que la sixième famille régresse. Hypothèses : contraste unique, aucun critique, aucune autre garde dégradée. Les critères N4/N5 par famille, la publication des effets négatifs et la distinction des scopes existent déjà ; ce test ne les contredit pas et ne démontre pas une promotion erronée réelle.

## Décision de qualité
- Ne pas présenter un PASS de mécanisme à B0 comme un gain de valeur métier ou une non-régression de toutes les familles. Les métriques humaines et strates existent déjà ; le manque porte seulement sur leur rôle décisionnel explicite dans ce contraste.
- Proposition à examiner avant gel QA : définir la marge de dégradation humaine admissible (ou compromis explicitement accepté) et les limites de régression par famille critique, sans moyenne compensant une violation. Si non spécifié, gain métier/non-régression spécialisée UNKNOWN. Aucun seuil numérique ajouté ici, aucun critère rétroactivement modifié.
- `PARK_PROTOCOL_CHANGE_PENDING_DISTINCT_REVIEW` ; réutiliser le référentiel TI02/TI07/TI08, pas de nouveau harnais ni registre. Un nouveau contrôle n'est utile que si la décision de sélection est effectivement engagée ou si le contrat change.
- Aucune indépendance formelle de reviewer revendiquée, aucun benchmark réel, aucun niveau N4/N5 ou gain produit prouvé. Aucune activation, promotion, modification ETAT, permission ou dépense.
