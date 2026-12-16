# R07 — garde de liaison entre callback M03 LeaseScope et grant M04

Date : 16 décembre 2026  
Type : témoin contractuel DEV evidence-only ; aucun patch produit.

## Verdict

- `PASS_SCOPE_R07_BOUND_LEASE_SCOPE_PROJECT_GUARD_PROTOTYPE_11_OF_11`
- `FINDING_EXISTING_M04_TUPLE_GUARD_DOES_NOT_BIND_CALLBACK`
- `LIMIT_GUARD_IS_NOT_PROVENANCE_OR_AUTHENTICATION`
- `PARK_M04_OWNER_DECISION_AND_FULL_CHECKOUT_REGRESSION`

## Contexte canonique et constat réutilisé

Le dernier `main` relu avant création est `4f6d9c5ca38447491736fcdb12749a210909ad8d`, ETAT blob `896499e43eb6292632ba403c8181e7bc0289613b`.

Le reçu R07 `support/r07-supervisor-m04-source-slice-composition-20261216` (HEAD `9470b00fe6d8717d674b31036806b296b2aab013`, reçu blob `4eaa173d92ad7cd0250645e6371105b710f0a296`) a déjà reproduit le cas suivant : callback M03 issu d'un bail p1, fourni au contrôleur M04 avec un `DocumentGrant` p2 ; la composition accepte une lecture synthétique p2. Le reçu qualifie cela de mauvais appariement du caller trusted, pas de bypass réseau ou d'escalade d'autorisation. Ce témoin n'a pas été rejoué.

Le M04 candidat `m04/controller-m03-project-binding-20261216` (HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, contrôleur blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`) vérifie `m03_scope[1] == grant.project` avant transport. Ce `m03_scope` reste un argument séparé du callback `is_running` : le test démontre qu'un tuple de projet p2 peut correspondre à un grant p2 alors que le callback lié reste celui du scope p1. Ce candidat ferme donc un contrôle adjacent, mais ne lie pas intrinsèquement le callback au scope comparé.

## Correction minimale éprouvée en scratch

Le nouveau M03 API retourne `lease, scope.is_running`. En Python, la méthode liée conserve l'objet `LeaseScope` dans `is_running.__self__`. Le M04 contrôleur pourrait vérifier avant toute construction de transport :

```python
from .core import LeaseScope

scope = getattr(is_running, "__self__", None)
if type(scope) is not LeaseScope or scope.project != grant.project:
    raise Refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE")
```

Ce contrôle conserve l'interface callback actuelle et vérifie que le callback est lié à un `LeaseScope` exact dont le projet correspond au grant M04. Le témoin exécute la méthode M03 `Supervisor.claim_document_scope` source-dérivée et le corps M03 `LeaseScope` source-dérivé ; il applique ce garde proposé avant un compteur de construction de transport stub.

## Test réellement exécuté

Environnement : CPython 3.13.5, Linux 6.18.64 x86_64.  
Commande : `python3 -I -S -B witness.py`  
Résultat : exit 0, **11/11 PASS** ; terminal `terminal.log`.

1. La méthode Supervisor retourne bien un bound method dont `__self__` est un `LeaseScope`.
2. Le projet de ce scope correspond au grant M03 utilisé.
3. Le chemin même grant passe et atteint le compteur transport stub.
4. Le callback p1 avec grant p2 est refusé avant incrément du compteur.
5. Le tuple M03 séparé p2 peut passer son égalité avec le grant p2 tandis que le callback reste lié à p1 : il ne lie pas le callback.
6. Une lambda caller-owned est refusée avant transport.
7. Un callable lookalike avec un attribut `__self__` non-`LeaseScope` est refusé.
8. Un callback dont le bail est stoppé est refusé avant transport.
9. Une instance `LeaseScope` forgée par du code in-process avec un Store always-active peut passer : le garde n'est pas une preuve d'authenticité.
10. Un grant différent mais du même projet (autre commit) passe : le garde lie le projet, pas le snapshot complet.
11. Le champ `LeaseScope.project` est frozen contre une mutation accidentelle.

Les compteurs ne simulent que le point d'entrée de construction ; aucun `GhReadOnlyGet`, transport, registre, HTTP ou accès réseau n'a été exécuté.

## Challenge et limites

Le garde proposé ferme le contre-exemple accidentel exact p1 callback / p2 grant, et rejette un callback arbitraire sans `LeaseScope`. Il ne transforme pas `LeaseScope` en capability cryptographique : son constructeur Python est public et un caller in-process délibérément malveillant peut fournir un faux Store. Il ne valide pas non plus l'origine/fraîcheur du grant, le commit/source, `objective_version`, l'identité de la requête ou la confiance du caller. Si le modèle de menace inclut un caller in-process hostile, un contrat émis par factory avec provenance contrôlée serait requis ; ce besoin n'est pas démontré ici et aucune nouvelle architecture n'est créée.

## Décision et propriétaires

- R07 fournit le contre-exemple et ce prototype de correction ; R07 ne modifie pas M04/M03.
- M04 doit décider s'il adopte le contrôle du bound method (`__self__`) dans `guarded_document_controller`, ou s'il maintient explicitement l'invariant du caller trusted et le garantit au callsite.
- Si le contrôle est adopté, le test maintenu M04 doit couvrir callback p1 + grant p2 refusé avant transport, same-grant nominal, callback arbitraire refusé et arrêt sticky ; puis exécuter les suites sur checkout exact.
- M03 doit conserver la construction du scope à partir de la claim exacte et le chemin trusted ; l'origine de requête et `objective_version` restent séparés.
- Le candidat M04 `controller-m03-project-binding` et le candidat `controller-owned-registry-scope` sont deux branches distinctes. Aucun rebase, merge ou combinaison n'est fait par R07.

Aucun code produit, PR, ETAT, permission, STOP/C2, service, runtime, coût, installation, déploiement, Oracle, Quant, projet réel ou activation n'a changé. L'activité physique des anciens fils reste UNKNOWN ; ce reçu ne revendique aucune prise de contrôle exclusive.
