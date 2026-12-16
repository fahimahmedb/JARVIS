# M06 — consommation des preuves R08 F29 : corps planifié, package, résidu et ordre

Date : 2026-12-16

**Disposition :** `PASS_SCOPE_R08_F29_EXPERIMENT_RECEIPTS_CONSUMED` / `NO_CHANGE_REQUIRED_TO_M06_ACCEPTANCE_CRITERIA` / `ADD_RESIDUAL_PAYLOAD_AND_OBSERVED_ORDER_IMPLEMENTATION_REQUIREMENTS` / `UNKNOWN_ASTRA_REPOSITORY_IDENTITY` / `PARK_NATIVE_RENDERER_AND_F29_ADOPTION` / `NO_PROMOTION`.

## Périmètre et anti-doublon

Cette revue M06 consomme les reçus R08 existants. Aucun test R08 n'a été rejoué, aucun script producteur n'a été réexécuté et aucune branche M01/M02/M04/Astra n'a été modifiée. L'inventaire des branches M06 ne contenait pas de reçu consommateur `r08-f29` avant cette revue.

## Identités canoniques

- Base JARVIS au démarrage de cette revue : `main@173e870cb2e79b0e5ee649568df1dd8e0fd55d73`; ETAT blob `6a688222619cd03748124ea21b1d167f8110ba3a`.
- Plan M06 résolu dans PR #28 : commentaires `7678948208` et `7678969606`.
- Skill candidat F29 du plan : commit `fe32ec8aa451d26fc1c26113f867a8ae6b39e8c0`, fichier `evidence/m06/relay-coverage-reuse-dev-20261213/receipt-skill-native-candidate/SKILL.md`, blob `486d74b7c5712d8c886bd9a8dfe87f3d5599a795`.
- Comparateur M01 : `tools/m01_context_fixture.py`, blob courant `94da930fb3309f0c5199a1ac98956c6e187deac37`, identique au pin R08.
- R08 paire gelée : branche `support/r08-f29-frozen-pair-20261214` à `629b1396731e30737664c5b04a5adcf6970b4e22`; reçu principal blob `6ce1ae309682faed0064b2ee5c2cbbdcc985e814`, package/section blob `6f4e53464f60ec9573ebb549d1db7f9b9cf7ff6d`, résidu blob `68c67c99fbc5be4e944f54d93cfaad49c0da2cae`.
- R08 ordre observé : branche `support/r08-f29-return-order-20261215` à `011fcd6e845846ad221b2e8d1e92be23ef47f089`; reçu blob `f5c0be466bc41dd3241005886edb12ff9ac5e0db`.
- Pins Astra II rapportés par R08 : branche `53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd`, `protocol.py` blob `b3270c0dd1f0bff9774deaa837e0c74cf6bcf1bf`, `evidence.py` blob `137383196ff4c4dc61f27bf937859edf06decdf5`, `strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`. Le nom du dépôt Astra n'est pas fourni dans les reçus JARVIS : identité du dépôt `UNKNOWN`, aucun fetch indépendant de ces blobs n'est revendiqué.

## Plan M06 déjà existant

Les commentaires M06 de PR #28 ont été retrouvés. Ils prescrivent notamment : même tâche/faits/grant, paire B/B+F29 contrebalancée, nouvelle session/cache, absence de contamination croisée, package entier et rendu exact épinglés, ordre et répétitions tracés, budgets/aliases/count-send pins conservés, et admission préalable. Le skill F29 du plan a été re-fetché au commit exact et son blob correspond.

Les résultats R08 ne changent pas les seuils d'acceptation du plan. Ils précisent trois exigences d'implémentation qui doivent rester distinctes : identité du package entier, identité des octets de section rendue, et contrôle du résidu hors section ; l'ordre doit être celui réellement observé, non reconstruit après coup.

## Résultats R08 consommés — portée exacte

1. **Corps planifié / paire gelée.** Le reçu rapporte 5 méthodes, 7 mutations négatives et 14 appels de comptage simulés : le comparateur générique accepte les mutations, tandis que l'adaptateur les refuse avant le callback de comptage. La paire nominale déclenche deux comptages simulés. Cela soutient l'épinglage exact des corps planifiés avant comparaison ; cela ne prouve ni le rendu Hermes natif ni une mesure réelle.
2. **Package contre section rendue.** Le reçu rapporte 4/4 méthodes. Un identifiant de package distinct donne `DRIFT` sans adaptation ; substituer le hash de section à l'identifiant de package peut produire `EXPOSURE_ONLY`, mais ne prouve pas l'identité physique du package. L'identité indépendante du package entier doit être vérifiée avant le mapping vers l'identifiant logique de traitement ; le hash de section reste une identité séparée.
3. **Résidu de payload.** Le reçu rapporte 4/4 méthodes : cinq variantes de champs communs passent de `EXPOSURE_ONLY` à `INCOMPARABLE` avec `RESIDUAL_CONTENT` sur les trois frames ; un contrôle négatif de 64 caractères reste accepté. Le contrôle doit couvrir le wrapper et les champs communs du package entier, pas seulement la section sélectionnée. Le wrapper testé est synthétique ; le rendu Hermes réel reste `UNKNOWN`.
4. **Ordre de retour.** Le reçu rapporte six permutations : une reconstruction a posteriori à partir des labels produit six expositions erronées ; le contrôle de l'ordre réel n'en accepte que deux ; l'ordre joint aux identités produit une exposition et cinq `INCOMPARABLE_ORDER`. Ordre absent : `UNKNOWN_ORDER`. Les traces discordantes/incomplètes : `INCOMPARABLE_ORDER`. L'ordre indépendant de fixture est supposé fiable, non authentifié par ce test.
5. **Compatibilité M01/Astra.** Les reçus rapportent `max_completion_tokens=4096` accepté structurellement par Astra mais refusé par M01 avant comptage (cap planifié 384), et `n_predict=384` accepté par M01 count-only mais refusé par l'allowlist stricte Astra. C'est une incompatibilité de profil à conserver comme `INCOMPARABLE/UNKNOWN`, pas une invitation à normaliser les aliases ou à affaiblir les gardes.

## Challenge et limites

- Le comparateur M01 actuel correspond au blob épinglé par R08 ; le skill F29 correspond au blob exact du plan M06.
- Les reçus R08 sont des témoins synthétiques/source-sliced, pas une intégration du package Hermes natif, pas un rendu réel, pas une preuve de résolution du root/section, d'état pristine, de dispatch, de count réel ou d'autorité.
- Les hashes Astra et le commit sont reportés, mais le dépôt Astra n'est pas nommé dans les reçus JARVIS : provenance externe non vérifiée indépendamment.
- Les références M06 PR #28 sont retrouvées ; aucun nouveau seuil ou critère n'est introduit.
- Aucun accès Oracle/Mac/modèle/projet réel, aucune dépense, installation, activation, merge, changement de `main` ou d'`ETAT.md` n'a été effectué.

## Décision

- `PASS_SCOPE_R08_F29_EXPERIMENT_RECEIPTS_CONSUMED` : les résultats soutiennent les contraintes du plan M06 sans démontrer un gain F29.
- `NO_CHANGE_REQUIRED_TO_M06_ACCEPTANCE_CRITERIA` : conserver la paire exacte, la contrebalance, les budgets, les aliases, le count/send pin et les gardes existants.
- Ajouter avant toute intégration native : (a) identité indépendante du package entier, distincte du hash de section ; (b) résidu sur le wrapper/champs communs ; (c) ordre/chronologie réellement observés et rattachés aux identités avant/après.
- `PARK_NATIVE_RENDERER_AND_F29_ADOPTION` : aucune activation ni adoption tant que l'admission OWNER et une qualification complète dans un environnement synthétique ou natif autorisé ne sont pas établies.
- F29 gain `UNKNOWN`; R8 et réel B/E `NON_EXECUTED`; C2 reste `STOP/BLOCK`; N4/N5 restent `BLOCK`.

**Prochaine action admissible :** après admission explicite, qualifier dans le même environnement le package natif réel, les octets de section, le résidu complet et l'ordre observé, en conservant les contrôles M01 existants. Ne pas rejouer les témoins synthétiques déjà consommés.
