# M02 — revue méthodologique distincte des contre-épreuves CPU / valeur

Date : 16 décembre 2026
Verdict : PASS_SCOPE_M02_TI_ESTIMAND_METHOD_REVIEW / FINDINGS_CONFIRMED / PARK_PR5_PROTOCOL_CHANGE_AND_INTEGRATION

## Sujet et identités

Revue de la réexécution primaire des contre-exemples CPU et valeur métier. Aucun changement de seuil, de protocole ou de code.

- Main courant à la reprise : `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- Contrat historique `docs/oracle/m02/04_STRATEGIE_TESTS.md` : blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.
- Proposition PR #5 : head `bff2ee0cd8ada57276f949162111e1b838d908d3`, `docs/oracle/M02_INTELLIGENCE_CAMPAGNE.md` blob `4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10`.
- PR #5 : OPEN/DRAFT, `mergeable=false`, aucune review GitHub formelle ; comparaison au main courant : 19 commits ahead / 840 behind, merge-base `e38c766fb812d45b9795a5940cf7781b25c66771`.
- Réexécution M02 : branche `m02/ti-estimand-primary-recheck-20261216`, HEAD `4f2a6ca89ca336564a7ea54b95e708ee6105dfdd`.
- Script `recheck.py` : blob `7544e61e89af186acf013c6b25d16257dee8e2d9`, SHA-256 `b6b137a9e174a2080336c8b9f8e536051ddbd4f349d633da3d2bfc33e6d876c4`.
- Journal : blob `faac060e176c65f1c355f0a59a849fc461764a18`, SHA-256 `5489b5271b679481c0dabb71841c32a9be5f7c211fe147de6b0671b3f1e88dad`.
- Reçu de réexécution : blob `2c179b8a17e9f37735fc6cb0d16c72b401ac6d61`.
- Reçus sources : CPU blob `9d41ef309d19565a4282571294793728539becfb`, utility blob `b150d45115d5438c61162cec43bbf6ca405cc391`, addendum CPU blob `8bf6970747c47f2a8db1ad757dd5cf0dd43d298a`.

## Contrat et critères relus

- Le contrat historique M02 stratégie de tests prescrit CPU-s et bootstrap stratifié par famille, mais ne fixe pas un estimand CPU primaire.
- La proposition PR #5 §3/§5 (notamment ligne 70) définit explicitement la borne conservatrice appariée (L_{CP}(p10;97,5\%) - U_{CP}(p01;97,5\%)), la marge de non-infériorité de -2 points, et la voie B0 : réduction CPU-s d'au moins 15 % avec borne basse du gain d'efficacité positive.
- La proposition demande aussi de mesurer les minutes humaines totales et les effets par famille, mais ne donne pas dans la règle B0 un seuil d'acceptation explicite pour le temps humain. Les seuils de PR #5 sont DRAFT, non des seuils canoniques gelés.

## Vérification arithmétique indépendante exécutée

Environnement de ce reviewer : CPython 3.13.5 / SciPy 1.17.0. Spot-check indépendant des estimands et des bornes ponctuelles ; le bootstrap 10 000 réplications du journal producteur n'a pas été rejoué.

### CPU — plan 6 × 12 équilibré

Les 72 paires du script sont six répétitions d'une même famille synthétique de 11 paires (10 → 5 CPU-s) et une paire longue (1000 → 1200 CPU-s).

- Totaux : référence 6 660 CPU-s ; candidat 7 530 CPU-s.
- Moyenne des réductions relatives par mission : +44,1667 %.
- Réduction du coût total : -13,0631 %.
- Le journal producteur rapporte les IC bootstrap stratifiés diagnostiques : macro [39,3056 %, 48,0556 %] ; ratio des sommes [-16,3221 %, -1,8519 %].

Le spot-check indépendant reproduit les deux estimands et leur inversion de signe. La stratification équilibrée ne choisit pas entre moyenne des ratios et ratio des sommes. Les six strates étant des copies identiques dans ce témoin, les IC sont uniquement diagnostiques ; aucune variabilité inter-familles réelle n'est représentée.

### Valeur humaine et régression familiale

La formule `lower(d)` du script correspond à la borne CP prescrite par PR #5 §5 ; elle utilise les deux bornes unilatérales 97,5 % avec Bonferroni.

- A : 240 missions synthétiques, aucune discordance de qualité ; borne basse -1,525281 % (au-dessus de la marge proposée -2 pp), économie CPU moyenne 20 % (minimum 18 %), mais +11 minutes humaines par mission = +2 640 minutes / 44 heures.
- B : 600 observations synthétiques, 70 discordances favorables et 10 défavorables ; différence agrégée +10 %, borne basse +6,164904 %, mais cinq familles à +14 points et une famille à -10 points.

Le spot-check indépendant retrouve exactement ces bornes ponctuelles et ces agrégats. Les exemples sont fabriqués : ils prouvent la possibilité logique, pas un effet JARVIS réel.

## Challenge et décision

1. **Estimand CPU :** finding confirmé. La règle B0 « réduction CPU-s >=15 % » reste ambiguë sans choix pré-enregistré entre gain relatif moyen par mission et économie cumulée. Le ratio des sommes répond à la capacité totale économisée ; la moyenne des ratios répond au gain relatif moyen d'une mission. Les publier séparément quand calculables et sélectionner l'estimand primaire selon l'objectif, avant observation.
2. **Valeur humaine :** finding confirmé. Un critère CPU peut satisfaire la règle numérique proposée alors que le temps humain total augmente fortement, puisque la mesure humaine est prescrite mais n'est pas un seuil B0 explicite. Ne pas présenter un PASS CPU comme un PASS de valeur métier ; la règle de compromis humain reste à décider avant gel.
3. **Familles :** finding confirmé. Un gain agrégé B0 ne démontre pas une non-régression de chaque famille. Les critères par famille de PR #5 pour N4/N5 sont distincts et doivent être appliqués à leur scope ; ne pas les déduire du seul agrégat B0.
4. Aucun seuil, poids, estimand, marge humaine ou marge de régression n'est choisi par cette revue. Aucun critère n'est modifié rétroactivement.

## Limites et non-actions

- Calculs et contre-exemples synthétiques déterministes uniquement ; les intervalles bootstrap restent diagnostiques, pas confirmatoires.
- Aucun modèle, Hermes, Qwen, benchmark réel, corpus final, holdout, évaluateur humain réel, runtime, endpoint, réseau, Oracle, Quant, C2 ou lot masqué consulté/exécuté.
- Aucun changement PR #5, main, ETAT.md, seuil, permission, service, coût, activation ou admission.
- C2 reste STOP / NON_EXECUTED.
- Revue conduite dans un fil M02 distinct ; ce reçu n'est pas une review GitHub formelle ni un APPROVE de PR #5. La branche PR #5 reste fortement divergente du main courant et nécessite réconciliation avant toute intégration.

Prochain geste admissible : décision QA/OWNER sur l'estimand CPU primaire et la règle de valeur humaine, puis réconciliation de la proposition PR #5 au canon courant. En attendant, efficacité et valeur métier restent UNKNOWN ; PARK maintenu.
