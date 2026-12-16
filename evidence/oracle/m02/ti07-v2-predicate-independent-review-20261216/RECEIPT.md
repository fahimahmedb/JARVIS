# M02 — revue statique distincte du candidat de prédicats TI07 v2

Date : 16 décembre 2026
Verdict : PASS_SCOPE_TI07_V2_PREDICATE_FRAGMENT_STATIC_REVIEW / NO_NEW_FINDING_IN_SCOPED_FRAGMENT / PARK_FULL_CHECK_INTEGRATION_AND_REFERENCE_EVIDENCE

## Sujet et base

Revue du candidat evidence-only v2 qui durcit les prédicats de référence humaine TI07. Cette revue ne modifie ni le candidat, ni le contrôleur original, ni main, ni ETAT.md.

- Main canonique à la reprise : `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- MANDAT : blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- ROADMAP : blob `5acf037462fd33c29af5c11c6bb14769a6a65a80`.
- Candidat v2 : branche `m02/ti07-human-reference-candidate-failclosed-types-v2-20261216`, HEAD `1ac466ed98819fa6485bfa2ac348f2571d4ffef5`.
- Candidat initial : commit `0d8b9899a16308bdb3fe651042f6f2618592cb1f`.

## Identités et preuves relues

- Comparaison v2 ↔ candidat initial : 3 commits ahead / 0 behind ; seuls trois artefacts evidence-only sont ajoutés.
- Helper `corrected_predicates_v2.py` : blob `479a92f544d2ce5149132dbba5d636347e3179bd`.
- Reçu candidat v2 : blob `f402b74b53f6f611a48727f69327f6230f547be3`.
- Journal candidat v2 : blob `462ef079dbc66896d8db86db1e95bf7477e9f53d`.
- Source du contrôleur original `challenge.py` : commit `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, blob `079714c2f8ec08310618782478ffa3f857bc25f4`.
- Contre-épreuve du contrôleur complet : `composition_probe.py` blob `1ae65e6c4871124af0b969f4df19daaacff6df37`, journal blob `aaa78883439b656a9e357ce436c3b6657a87e806`.

## Revue du fragment v2

Lecture statique du helper et du journal ; aucun test n'a été rejoué par ce reviewer.

- `id_set` valide le type liste, la cardinalité, les chaînes non vides et l'unicité avant toute construction de `set()` ; cela traite les identifiants non hashables et les registres auteurs absents/malformés.
- `horizon_guard` exige une valeur exactement de type int ou float, strictement positive et finie ; les booléens, NaN, infinis, zéros, négatifs et chaînes sont refusés.
- `rater_guard` vérifie les listes/dictionnaires, l'unicité et la séparation auteurs/évaluateurs, puis les marqueurs blind/independent/identity_hidden/variant_order_hidden/human/qualified et la syntaxe du reçu de qualification.
- `adjudicator_guard` valide le booléen disagreement et, si nécessaire, un tiers distinct, humain, qualifié, aveugle et doté d'un reçu syntaxiquement SHA-256 valide.
- Le journal annonce 38/38 résultats attendus, avec contrôles nominaux, IDs non hashables, registre auteur vide/malformé et adjudicateur. Ce résultat est réutilisé comme preuve du producteur, pas revendiqué comme exécution de ce reviewer.

Aucun défaut nouveau n'a été trouvé dans le fragment tel qu'il est écrit. Cette conclusion est limitée à ces prédicats isolés.

## Challenge du raccord complet

Le candidat v2 n'est pas appelé par le `check()` du contrôleur original. Le code original définit `check(p)` et exécute ses propres contrôles ; aucune intégration du helper v2 n'apparaît dans ce chemin.

La contre-épreuve complète déjà publiée confirme :
- 5/5 entrées malformées produisent un TypeError avant verdict : claim.level, reliability.statistic, metric_axes, rater ID et author ID non hashables.
- 7/7 entrées malformées ou non finies peuvent produire un faux PASS : horizon NaN/infini, critical_failure absent ou égal à 1, IDs évaluateur/auteur/arbitre composés d'espaces.
- Le wrapper scratch-only retourne UNKNOWN sur les 12/12 nouveaux cas, mais ne modifie ni le contrôleur ni le candidat v2.

Même une intégration mécanique du fragment ne couvrirait pas à elle seule claim.level, reliability.statistic, metric_axes et le type/présence de critical_failure. Le contrôleur complet exige une correction et une suite de régression dédiées.

## Contrat et limites

Le helper v2 ajoute pour chaque évaluateur et arbitre les champs `human`, `qualified` et `qualification_receipt_sha256`, absents des fixtures du contrôleur original. MANDAT INT05 et ROADMAP M02 exigent une correction externe, une référence crédible, des oracles indépendants et un horizon humain ; les sources canoniques lues ici ne spécifient pas explicitement ces trois champs pour chaque évaluateur. Leur statut comme critères obligatoires reste UNKNOWN dans ce lot : ne pas les rendre normatifs par simple intégration technique ni modifier les seuils après observation.

Le hash est validé syntaxiquement seulement : un SHA composé de 64 zéros passe volontairement. L'authenticité du reçu, l'identité réelle, la qualification humaine, l'indépendance effective et l'existence d'une référence réelle restent UNKNOWN. Aucun niveau N1–N5 n'est démontré.

## Décision et non-actions

- PASS limité à la revue statique du fragment v2.
- PARK de l'intégration au contrôleur complet, des champs de qualification supplémentaires tant que leur statut normatif n'est pas établi, et de toute adoption sans preuve humaine réelle.
- Prochain geste admissible : intégrer uniquement les gardes de type/forme déjà justifiés par les critères gelés, ajouter les 12 contre-épreuves au test complet et faire relire le diff intégré séparément ; ne pas lancer C2 ni utiliser une référence humaine réelle sans admission.
- Aucun modèle, Hermes, Qwen, runtime, évaluateur humain réel, référence réelle, corpus final, holdout, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation utilisé ou modifié.
- C2 reste STOP / NON_EXECUTED. Aucun source produit, candidat, PR, main ou ETAT.md modifié.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
