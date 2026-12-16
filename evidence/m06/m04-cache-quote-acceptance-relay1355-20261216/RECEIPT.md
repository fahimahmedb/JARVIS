# M06 — raccord cache M04 → citation L10, témoin isolé

## Décision

PASS_LOCAL_FRAGMENT_WITNESS / NO_CHANGE_REQUIRED_GUARD / PARK_NATIVE_COMPOSED_ADOPTION. Ne pas réutiliser les 25/25 projections M04 comme preuve de citation positive. Le banc M04 reste valide dans son périmètre. Proposition de fixture seulement : remplacer SYNTHETIC_MARKER_i par SYNTHETIC MARKER i, sans modifier la taille, la pagination ni le critère de citation. Aucune modification du produit ni du banc M04.

## Provenance et exécution

Base main observée : ac0f098d81e931ec647296857dd318aac7a87965. ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Mandat 7e70cc8ad2c11bf31135ba49f27c8f24862b2224. AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc. Dernier reçu M06 observé #7771348313 (25d2e1f1bae6d37fd3dc7afd86b2b84a8053092a) préservé, non rejoué. Cessation physique du fil précédent UNKNOWN ; aucune revendication d'exclusivité. Branche de preuve isolée, pas de modification main/ETAT.

Producteur M04 be7e5850a254c9e2112cb8aebb946f5e31ee2be6 : reçu 827237c21366f60fb3d23cc5774d04be55689769, test 7c2f522dad29ba7aa74f07b54816f2c66f6ae93c. Les résultats rapportés 25/25, 71/128 appels synthétiques et 57 de réserve n'ont pas été rejoués.

Plan prépublié fca66ae54d7c81e41411f26f3c83479290bc8e03. Runner prépublié 7bc3da3fc00a316e5e6580089bb125b9f62734b6, blob bc9f6df3f5c2d26e4a70e15c484895aebf2ab0c5, SHA256 4b50f09add6900e60c060ce76b5c3400f18384de74a7d6c3cbecbb1e3b56e9f5. Identité locale vérifiée avant exécution. CPython 3.13.5, environnement local isolé, env -i, python3 -I -S -B, données exclusivement synthétiques. Terminal commit 3e17cf1ad8f31bd68a77697f3276e58e40190763, blob 4a1b9061903db1b0a2267af65354260ec566e9f8, SHA256 9a6fec0147f236ac9a069d568820b105b97c9a8001981405101d7cc054fbb063, relu distant identique au blob local. Horloge locale non attestée indépendamment.

## Résultat observé

19 contrôles distincts, exit 0 : sept refus QUOTE_SIZE avec les marqueurs historiques à un mot ; sept acceptations avec trois mots, même taille (9167, 9702, 183581, 13688, 1219, 559, 565 octets), 18 pages par bras ; cinq refus attendus (citation absente, ambiguë, traversant LF, autorité révoquée, page altérée). La garde trois mots est conservée. Le succès est limité à BOUND_TEXT_ONLY, claim UNKNOWN, authority False, controller COMPLETE, modèle EXCERPTS_ONLY.

Le témoin utilise des fragments exacts des huit blobs source listés et hachés dans terminal.log, des façades de modules, le callback d'autorité synthétique et une fixture indépendante de localisation des matches. Il ne constitue pas un import du package entier, une exécution Hermes, une admission, une preuve runtime ou end-to-end. Les blobs de source et les fragments sont distingués. Le nombre d'appels 71/128 n'a pas été mesuré sur la fixture modifiée ; aucune revendication de gain. Revue indépendante non réalisée.

## Frontières et prochain geste

C2 STOP/NON_EXECUTED ; N4/N5 BLOCK ; F24 réel/R8 non admis ; F29 gain UNKNOWN ; T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION préservés. Aucun accès Oracle/Quant/projet réel, coût, activation, permission supplémentaire, ni modification de règle.

M04/R07 : si leur lot admis nécessite une preuve composée positive de citation, utiliser une fixture trois mots de longueur constante et transmettre les véritables pages de ce banc au consommateur M06, mesurer à nouveau le budget et conserver les cas négatifs. Ne pas rejouer ce témoin sans changement matériel. M06 : consommer la preuve composée lorsqu'elle existe ; ne pas promouvoir le résultat local.
