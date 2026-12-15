# M02 — garde du Request HTTPX réel au second tour B/E (15/12/2026)

Statut : **PASS_SCOPE_REVISION_REQUEST_OBJECT_BINDING_ONLY** après correction ciblée. DEV pur ; non raccordé au caller natif ; aucun modèle, réseau, dispatch, retry, claim, effet Oracle ou Quant.

## Base et objets exacts

- Base candidate avant challenge : branche `m02/be-budget-continuation-20261215`, commit `b3152bbf0bcb2476e993c78fc39d2c3bcfd14084`.
- Source avant correction : blob `4043b3bf05489b27295e59bae471bf7ab9ae1ecf` (12 964 octets).
- Test avant correction : blob `011ef3a353251fa297a7c57dce85eaf5c0c5ad68`.
- Source corrigée : blob `e8ff5b605246fb20f3620d279cfc2e949459a6d1` (13 653 octets).
- Test corrigé : blob `7311131822860b0bf3b26586fde33c39ef1450be` (14 méthodes).
- Branche PR23 `m02/relay-mission-accounting-20261213` : HEAD `096806682b863af4bf89190b66798074aaf5a030`.
- Branche d'archives B/E `m02/be-budget-continuation-20261215` : HEAD `a7919bdac44bee9e0763a87301544876bf837e35`.
- Les deux branches portent maintenant les mêmes blobs source/test corrigés.

## Contre-exemple observé avant correction

`RequestCapture` est une dataclass gelée, mais conserve une référence vers un objet `httpx.Request` mutable. `check_revision_request()` comparait le corps capturé et les budgets du JSON stocké, sans relire l'objet Request effectivement susceptible d'être envoyé au second tour.

Reproduction scratch avec le corps exact de la fonction provenant du blob source `4043b3...` :
1. capture d'une révision dont `max_tokens=96` ;
2. mutation de l'objet `request._content` après capture vers `max_tokens=4096` ;
3. `capture.body` restait à 96, l'objet Request à 4096 ;
4. l'ancienne fonction retournait malgré tout `REVISION_BODY_MATCH`.

C'est un défaut concret du garde DEV, pas une preuve d'envoi réel ni de vulnérabilité du runtime natif. La même absence de vérification concernait la méthode HTTP et l'URL de l'objet revision.

## Correction minimale

Avant de comparer les budgets et l'historique, le garde relit maintenant `revision_capture.request` et exige :
- objet exact `httpx.Request` ;
- méthode POST ;
- URL égale à l'URL capturée ;
- contenu courant strictement égal aux octets capturés.

Une dérive retourne `EXCHANGE_DRIFT`. `httpx.RequestNotRead` échoue fermé. Le docstring précise que le caller doit appeler le garde au point réel d'envoi puis envoyer ce même objet sans mutation ; la fonction ne rend pas l'objet immuable et ne donne aucune autorité d'exécution.

## Vérification réellement exécutée

Environnement scratch local Python 3.13.5 / HTTPX 0.28.1 :
- avant patch : nominal accepté ; contre-exemple confirmé (corps capturé 96, Request réel 4096, retour `REVISION_BODY_MATCH`) ;
- après patch : nominal toujours `REVISION_BODY_MATCH` ;
- mutation du corps, de la méthode GET et de l'URL : `EXCHANGE_DRIFT` dans les 3 cas sur 3 ;
- zéro réseau, zéro modèle, zéro dispatch.

**Limite de test :** le harnais a exécuté le corps de la fonction exacte repris du blob pré-correction, puis la correction minimale correspondante. Le nouveau test unitaire est ajouté au fichier versionné, mais la suite complète `test_m02_feedback_exchange.py` n'a pas été relancée contre un checkout complet après patch. Ne pas revendiquer 14/14.

## Preuves historiques distinctes — ne pas additionner

- `exchange-final.log` : 13/13 sur le raccord antérieur, avant le candidat budget `4043b3...`.
- `INITIAL.md` : 5/5 sur le garde budget initial, candidat `4043b3...`.
- `TWO-TURN.md` : 5/5 nouveaux tests sur la composition deux tours, candidat `4043b3...`.
- Les archives reproductibles restent dans [la branche B/E](https://github.com/fahimahmedb/JARVIS/tree/m02/be-budget-continuation-20261215/evidence/oracle/reuse/m02-dedicated-model-20261213/native-response-adapter/be-budget-20261215).

Ces tests sont des lots distincts et leurs comptes ne sont ni additionnés ni présentés comme une suite unique. Le patch du Request live n'est couvert que par le scratch ciblé décrit ci-dessus et le nouveau test versionné.

## Limites et prochaine action

- Le garde reste un adaptateur DEV ; il n'est pas intégré au vrai caller natif.
- Le check doit être placé immédiatement à la frontière de send. Une mutation après son retour reste possible si le caller ne respecte pas le contrat.
- Identité/autorité/STOP, consume atomique, budget total, session fraîche et authenticité transport restent des responsabilités du contrôleur existant.
- Revue indépendante non réalisée ; aucune promotion ou fusion.
- Prochaine action utile : revue distincte puis raccord au caller réellement admis, avec contrôle du même objet Request immédiatement avant send. Aucun modèle n'est requis pour ce lot.

C2, R4, STOP, permissions, Quant, main et ETAT inchangés par cette correction.