# R08 - repair integrite du lot origin-calibration-drift

Disposition: PASS_SCOPE_EVIDENCE_INTEGRITY_REPAIR / NO_REPLAY_OF_SCIENTIFIC_WITNESS / PARK_ORIGIN_INTEGRATION_AND_PRODUCT_ADOPTION

## Provenance
- Finding consommateur: M06 receipt commit `0e7b84909cedf1a5f936b42ea8fc82bb465a482e`, blob `79af41dcf906b8a8798da78d9f82cd8ce4b29146`.
- Branche R08 source: `support/r08-origin-calibration-drift-20261216`, HEAD `d906b4d4030da65d8ca06bd0d617fb45fef19bb0`.
- Branche de reparation: `support/r08-origin-calibration-integrity-repair-20261216`.
- Le pre-enregistrement reste strictement inchange: `PRE_REGISTERED.json` blob `5e86ecc2677686d358a54f2e761effc93c8d1c49`.

## Reconciliation complete du manifeste initial
Recalcul SHA-256 UTF-8 sur les 9 fichiers exacts a la tete R08 initiale: 6/9 concordent, et non 7/9 comme indique dans le premier controle M06. Trois ecarts ont ete observes:
1. `PRE_REGISTERED.json`: SHA-256 reel `2b5197c19212ef1571c682571ab3766671ad5d28134c387657663b438f74d4f5`, au lieu de `e8a4a268bcadbd3d2d929d7b118c5ec7ac296d4d758b106871337357b671f08a`. Le blob Git du pre-enregistrement est stable; le fichier n'a pas ete modifie.
2. `source-pins.json`: SHA-256 reel avant correction `5a3a874d7587c35ea8ad733549e111daab693571dfe731f94b2ae14962468554`. La ligne correspondante de `SHA256SUMS` contenait 65 caracteres hexadecimaux et ne pouvait pas etre une empreinte SHA-256 valide.
3. `witness.py.gz.b64`: blob initial `c983687945d851fc79e78d61e67001eb16fc54ac`, 6,180 octets, SHA-256 `5970011fc6f20831d44ff03af241babb84679688bf607daa1f9d045576b40050`; le LF final manquait.

Les six autres entrees initiales sont confirmees conformes: `PRE_REGISTERED.md`, `PRE_REGISTERED_ERRATUM.md`, `RECEIPT.md`, `RESULTS.json`, `terminal.log`, `witness.py`.

## Corrections minimales
1. `PRE_REGISTERED.json`: contenu et blob preserves; seul le SHA-256 de reference dans `source-pins.json` et `SHA256SUMS` est corrige.
2. `witness.py.gz.b64`: ajout du seul LF final manquant; texte base64 hors LF identique. Nouveau blob `8edb64846ca4802942981c71a0be9beea2e60c8b`, 6,181 octets, SHA-256 `0e7d1a9d9ffdb384a7b24b6a350bd2a3e03a34976b64388e8791438ead385d18`, conforme au pin deja attendu.
3. `source-pins.json`: champ preregistration corrige; nouveau blob `3002c4abc16afc6239b94d699bb822a95df8e80b`, SHA-256 `4bb9ecc861d2ddd7aca5c14cbc83f63d6578bf06e5bdd8426bdca4148e7399ee`.
4. `SHA256SUMS`: trois lignes corrigees; les 9 entrees preexistantes ont ete relues depuis GitHub au commit `5461732f0c8897465970d740e95be277950b2074` et verifiees 9/9 PASS.

## Verification et limites
Le calcul SHA-256 a passe le vecteur standard `abc`. Le blob Git de `PRE_REGISTERED.json` reste identique avant/apres. Le JSON source-pins annonce exactement le SHA-256 et la taille de l'archive corrigee. Aucun loader, temoin scientifique ou calcul metier n'a ete rejoue.

Aucune source Astra, aucun resultat, terminal, critere ou pre-enregistrement modifie. Aucun changement main, ETAT, PR ou branche M06. Aucune integration par origine, aucun ledger runtime, aucune transaction native D01, aucun modele, runtime, Oracle, Quant, projet reel, permission, cout, STOP ou activation. Les donnees et origines restent synthetiques; l'independance reelle et l'utilite produit demeurent UNKNOWN/PARK.

## Suite
M06 peut reconsommer cette correction d'integrite sur le nouveau SHA. L'integration par origine et l'adoption produit restent PARK jusqu'a un contrat de provenance/origine, un budget global effectivement possede et la revue/qualification distincte du titulaire.

## Final readback verification

- Post-commit readback of `c4647983b426e296bab8e657b2172c8777e90fd4`: all 10 entries then present in `SHA256SUMS` were re-fetched from GitHub and SHA-256 checked: 10/10 PASS.
- SHA-256 implementation passed the standard `abc` test vector.
- This check validates evidence-byte integrity only; it does not rerun the witness, loader, science tests, or any model/runtime.
