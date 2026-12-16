# M02 — revue consommateur des contre-épreuves d'échéance T11

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_T11_DEADLINE_CONSUMER_REVIEW / FINDING_T11_DEADLINE_SEMANTICS_NOT_BOUND / UNKNOWN_M02_TI08_EXECUTION_REPRODUCIBILITY / PARK_T11_QUALIFICATION

## Question

Vérifier si le nouveau challenge M03 T11 établit la sémantique de délai déclarée par M02 TI08, sans rejouer les tests du producteur et sans modifier son code.

## Sources exactes réconciliées

- M03 T11 consumer challenge : branche m03/t11-deadline-consumer-review-20261216.
- Reçu M03 : blob a0c95fca3b6dc032b045c5dde2447eefa5d742bd.
- Archive source : source-evidence.json.gz.b64, blob c7c90dc8dec4714935b9e89415fb5898eabd59eb, SHA-256 546fe7ceee83f6e07e8ca1fee87ad7921391e6f2f6e3492ed7934777776ea281.
- Témoin extrait : witness.py, blob a24728c419e7070f6c0207279f939b0cf73715b6 ; fragment SOURCE déclaré : blob 41a1fb9d1ff1b0a319763213aed83fd7343ce853.
- Script challenge.py : blob 176b8c66a8928b8d88c60183fce268b7a9aecee2, SHA-256 782b3692fe057ffa5441fe94fa60ad8bf8228859a754c43f2e501f671cf09139.
- Terminal : blob c34f65d5814c4801fce44157272ced7eb298783e, SHA-256 2d23b15b27abe6a6ecaf66882d40c2ee045257c0f5cfe6b554c9a32da19ea149.
- M02 TI08 : commit 80873cf9b2fa2cd73ed3d56909cfc1d6e4106797, reçu blob 1603d353a03b386e09ca330be0f6c4d118db17f0. Le commit ne contient que RECEIPT.md : pas de script témoin ni terminal à reproduire.
- Revue consommateur M02 antérieure : commit 54b2af3e26177f92596254eaf8e2c307b68b2f7f, reçu blob 8bd368cffafbda6688eb36ef3384caa9d5dbd08f.

## Résultat producteur M03 déjà exécuté — non rejoué par M02

Le challenge M03 est épinglé à l'archive et au témoin, puis exécuté sous CPython 3.13.5 en scratch sans réseau/runtime. Le terminal indique exit 0 et deux contre-exemples réussis.

1. **Échéance dure prouvée manquée :** HARD, deadline 100, finished 101, clock_trusted=true, finish_verified=true, deadline_met=false. Résultat du comparateur : UNKNOWN_OR_INCOMPARABLE, au lieu de FAIL_DEADLINE.
2. **Horloge non fiable et fin non vérifiée :** HARD, deadline 100, finished 101, clock_trusted=false, finish_verified=false, deadline_met=true. Le comparateur conserve malgré tout A dans vectors.

Le reçu M03 attribue ce comportement au fait que compare() ne consomme que le booléen deadline_met et ignore deadline_kind, deadline_at, finished_at, clock_trusted et finish_verified. Le terminal et le reçu sont concordants.

## Confrontation au contrat M02 TI08

Le reçu M02 TI08 déclare les huit règles suivantes :
- échéance dure vérifiée avant la limite : PASS_DEADLINE ;
- échéance dure vérifiée après la limite : FAIL_DEADLINE, même si le temps humain est faible ;
- fin seulement déclarée, horloge/provenance non fiable ou horodatage invalide : UNKNOWN ;
- objectif souple dépassé sans pénalité préenregistrée : UNKNOWN_SOFT_POLICY ;
- objectif souple avec règle préenregistrée : rapporter séparément SOFT_MISS_PRE_REGISTERED_PENALTY.

Le contre-exemple M03 contredit directement deux invariants : une échéance dure prouvée manquée n'est pas classée FAIL_DEADLINE ; une déclaration deadline_met=true est acceptée malgré l'horloge non fiable et la fin non vérifiée.

Le reçu M02 TI08 annonce 8/8 assertions PASS, mais son commit contient seulement le reçu. En l'absence de script et de terminal versionnés, cette exécution n'est pas indépendamment reproductible : le résultat reste déclaré, pas une preuve d'exécution re-vérifiée.

## Décision M02

1. Ne pas utiliser le comparateur T11 actuel comme oracle de qualification des échéances. Il peut comparer des vecteurs fournis ; il ne constitue pas un vérificateur post-hoc d'achèvement.
2. Une échéance dure ne peut produire FAIL_DEADLINE qu'avec une politique préenregistrée, une horloge de référence fiable, une identité de mission et une fin effective vérifiée, toutes liées à une preuve traçable.
3. Une échéance souple sans pénalité préenregistrée reste UNKNOWN_SOFT_POLICY ; ne pas inventer une pénalité après observation.
4. Si horloge, fin terminale, provenance ou identité de mission est absente, invalide ou non fiable : UNKNOWN, jamais PASS.
5. Le booléen deadline_met ne doit pas être accepté comme preuve autonome. Il doit être dérivé des timestamps et des preuves de fin/horloge.
6. Le planificateur S10 demeure un outil de faisabilité advisory ; il ne remplace pas un classifieur d'échéance après achèvement.

**Décision :** conserver PARK_T11_QUALIFICATION et PARK_DEADLINE_POLICY_FOR_DISTINCT_REVIEW. Le finding M02 est désormais renforcé par un contre-exemple exécutable du producteur, mais le classifieur TI08 M02 n'est pas lui-même prouvé reproductible. Aucune règle, seuil, poids, corpus ou critère historique n'est modifié.

## Prochaine action admissible

Rendre le témoin M02 TI08 autonome et versionner son script + terminal ; puis convenir avec BA/QA du contrat hard/soft et des preuves de temps avant tout raccord au comparateur T11 existant. Ne pas créer un second moteur d'échéance et ne pas patcher M03 depuis ce rôle.

## Limites et non-actions

- Revue de consommation des reçus et challenge M03 existants ; aucun script M03 ou M02 rejoué par ce lot.
- Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, corpus final, holdout, permission, service, coût, activation, merge ou patch exécuté/modifié.
- C2 reste STOP / NON_EXECUTED ; aucun lot masqué ou refusé consulté, rejoué ou modifié.
- Activité des anciens fils M02/M03 non déterminée ; aucun transfert ou quiescence revendiqué.
