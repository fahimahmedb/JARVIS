# M03 T11 — consumer challenge des échéances

**Verdict :** `PASS_SCOPE_T11_DEADLINE_CONSUMER_COUNTEREXAMPLE` / `FINDING_T11_DEADLINE_SEMANTICS_NOT_BOUND` / `PARK_T11_QUALIFICATION`.

## Identité et sources épinglées

- Base `main` au démarrage : `ea50109e16a2272dd3bb706d48681b96d25426d3`.
- Branche evidence-only : `m03/t11-deadline-consumer-review-20261216`.
- Témoin M03 T11 source : commit `461557c6e609a067480b01bae1720b6128f53a4b`, archive `evidence.json.gz.b64` blob `c7c90dc8dec4714935b9e89415fb5898eabd59eb`, SHA-256 `546fe7ceee83f6e07e8ca1fee87ad7921391e6f2f6e3492ed7934777776ea281`.
- Archive source recopiée sans modification dans cette branche : `source-evidence.json.gz.b64`, même blob `c7c90dc8dec4714935b9e89415fb5898eabd59eb`.
- `witness.py` extrait de l'archive et recalculé : Git blob `a24728c419e7070f6c0207279f939b0cf73715b6`; fragment `SOURCE` déclaré par le témoin : Git blob `41a1fb9d1ff1b0a319763213aed83fd7343ce853`.
- M02 TI08 : commit `80873cf9b2fa2cd73ed3d56909cfc1d6e4106797`, reçu blob `1603d353a03b386e09ca330be0f6c4d118db17f0`. L'arbre exact de ce commit contient uniquement `RECEIPT.md` pour ce lot : aucun script témoin ni terminal à réutiliser ; ses 8/8 assertions restent une déclaration du reçu, pas une exécution reproductible indépendamment.

## Challenge exécuté

- Script : `challenge.py`, Git blob `176b8c66a8928b8d88c60183fce268b7a9aecee2`, SHA-256 `782b3692fe057ffa5441fe94fa60ad8bf8228859a754c43f2e501f671cf09139`.
- Terminal : `terminal.log`, Git blob `c34f65d5814c4801fce44157272ced7eb298783e`, SHA-256 `2d23b15b27abe6a6ecaf66882d40c2ee045257c0f5cfe6b554c9a32da19ea149`.
- Environnement : CPython 3.13.5, bibliothèque standard, scratch local, aucune connexion, aucun runtime ou service.
- Commande : `python3 -I -S -B challenge.py`.
- Exécution : exit 0 ; deux assertions de contre-exemple réussies. Le script vérifie les Git blobs de l'archive et du témoin avant d'exécuter le comparateur épinglé. Il importe le code sans invoquer ni rejouer sa suite originale de 7 tests.

### Résultats observés

1. **Échéance dure prouvée manquée :** la fixture A porte `deadline_kind=HARD`, échéance 100, fin 101, `clock_trusted=True`, `finish_verified=True`, et `deadline_met=False`. Le comparateur M03 T11 classe A `UNKNOWN_OR_INCOMPARABLE`, pas `FAIL_DEADLINE`.
2. **Horloge non fiable et fin non vérifiée :** la fixture A porte échéance 100, fin 101, `clock_trusted=False`, `finish_verified=False`, mais `deadline_met=True`. Le comparateur conserve A dans `vectors` : ces champs de preuve ne sont pas consommés.

La fonction `compare()` du témoin ne consomme qu'un booléen `deadline_met`. Elle ne distingue pas échéance dure/souple, ne lie pas horloge et fin à des preuves, et ne peut pas produire la distinction annoncée par le reçu M02 entre `FAIL_DEADLINE`, `UNKNOWN_SOFT_POLICY` et `UNKNOWN`.

## Challenge contradictoire et décision

Le contrat déclaré par le reçu M02 TI08 indique : échéance dure prouvée manquée → `FAIL_DEADLINE` ; objectif souple sans pénalité préenregistrée → `UNKNOWN_SOFT_POLICY` ; horloge/fin non fiables → `UNKNOWN`. Le témoin M03 T11 actuel n'intègre pas cette sémantique. Le reçu M02 n'ayant pas de témoin ni de terminal, sa fonction de classification ne peut pas encore être réutilisée comme code exécutable prouvé.

**Décision :** conserver `PARK_T11_QUALIFICATION`. Le témoin de comparabilité humaine 7/7 existant n'est pas rejoué ni promu. Aucun seuil, poids, politique ou critère n'est modifié. Pas de patch produit ni de second moteur d'échéance.

**Prochaine action admissible :** obtenir un témoin/terminal M02 TI08 vérifiable ou faire geler par BA/QA l'oracle T11 exact ; ensuite raccorder cette classification au comparateur T11 existant et tester les trois issues, sans assouplir les critères.

## Reuse check — S10 residual deadlines

- S10 receipt: `evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/s10-residual-deadline-dev/RECEIPT.md`, blob `db3e3e4deaba39767606cd874c5e30caed873f3a`.
- Exact candidate patch: `astra-residual-deadlines.patch`, blob `eb428766e40d33d2b05744d40145332c5acc438c`. Archive `deadline-evidence.json.gz.b64`, blob `f74b33388c7603229e5ebb2002f4fb0aa7741563`, gzip SHA-256 `a7bd29264b62488808c8097a3085a5148dbc06281053221957e1b7e20ee6d2d2`. Extracted pins recalculated: `residual_excerpt_deadline.py` `7ec29b3335139357519f913645504bc477dcd15b`, `test_deadline_residual.py` `5a25f998d1043a7a725b8dd61ae87b45ae7a767b`, `terminal.log` `1ecb366dfe3371f22a17dce37450535578f7449b`.
- Scope observed in the exact source/test: advisory portfolio feasibility under externally supplied absolute `start` and per-task `due`; dependencies consume elapsed serial time, invalid/unattested clock context fails closed, and output keeps `execution_authorized=False`. It returns a feasible advisory plan or an empty/infeasible plan; it does not observe a task's actual completion event, bind `finished_at` to an external receipt, or emit `FAIL_DEADLINE` / `UNKNOWN_SOFT_POLICY`.
- Related S08–S10 recourse seam receipt, blob `eebe3f9b9524c43a99a0f4c1a1b9d0ac1dc6e6b0`, also reuses S10 portfolio feasibility for hard transition constraints; it explicitly says caller must supply independently attested current budget, clock, deadlines and dependencies. It is not an observed-completion classifier either.
- **REUSE decision:** retain S10 for planning feasibility only. It cannot replace the missing T11 post-hoc deadline oracle. No S10 tests were re-run in this review; the archived source and receipt were inspected. Do not map an empty advisory plan to a measured deadline failure without an attested completion event and pre-registered hard/soft policy.

## Limites

- Le test exécuté porte uniquement sur le comparateur synthétique T11 épinglé et deux contre-exemples ; il ne qualifie ni le produit, ni un horloge/runtime, ni une échéance réelle.
- Aucun test original T11 7/7 rejoué ; aucun test M02 TI08 rejoué.
- Aucun code produit, PR20/PR99, M01/M02/M04/M05/M06, Oracle, Quant, projet réel, permission, dépense, STOP ou activation modifié.
- La préparation T10 QA reste distincte et inchangée ; activité du précédent chat M03 non déterminée, aucune quiescence revendiquée.
