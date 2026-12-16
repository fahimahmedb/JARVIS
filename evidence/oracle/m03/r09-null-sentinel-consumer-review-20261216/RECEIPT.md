# M03 — revue de consommation du correctif R09 NULL sentinel

**Disposition :** \`PASS_SCOPE_M03_SENTINEL_SOURCE_SLICE\` / \`NO_CHANGE_REQUIRED_TO_SENTINEL_CANDIDATE\` / \`PARK_R09_JOIN_PRODUCT_ADOPTION_PENDING_CANONICAL_SCOPE_AND_PACKAGE_SUITE\`.

## Autorité et périmètre

Lot M03 evidence-only, limité à la correction proposée par R09 pour distinguer un identifiant de tâche SQL \`NULL\` d'une absence de ligne dans le constructeur streaming LEFT JOIN.

Ce témoin est un contrôle M03 autonome du candidat ; il ne s'agit pas d'un test auteur R09, d'un nouveau benchmark R09 ni d'une relance de ses six scénarios. La branche R09 n'a pas été modifiée.

Aucun changement de code produit, de test maintenu, de schéma, de branche candidate produit, de permission, de service, de runtime, de modèle, d'Oracle, de Quant-Trade, de projet réel, de credential, de coût, de STOP ou d'activation. Aucun accès réseau ou distant pendant l'exécution. Aucun merge, rebase ou PR.

## Identités exactes

- Base de création de ce reçu : \`main@156b996879652f39193513b4ddfe17be36a52e8d\`.
- ETAT blob à cette base : \`6b000a0b9073419dab142f1ab3c26fc338078602\`.
- Source actuelle relue : \`jarvis/core.py\`, blob \`c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601\`.
- Sujet R09 : branche \`support/r09-m03-join-null-task-key-challenge-20261216\` @ \`aa2b2c0cf20f60eaa319fad4db9b98ed77d0b919\`; \`subject_constructor_join.py\` blob \`b26f4456b904b5b249bda7d2eb5d4aed7572ba15\`.
- Correctif proposé : \`candidate_fixed.py\` blob \`83f4167e0ee63985d22535c0cc809cea439da9d3\`.
- Reçu R09 du challenge NULL : blob \`391a0d5ce01232631acf95ff0421aa5be7208981\`.
- Branche de ce lot : \`m03/r09-null-sentinel-consumer-review-20261216\`, créée depuis le main ci-dessus. Les sources R09 restent sur leur branche divergente ; aucun rebase/merge.

## Vérification réellement exécutée

Commande : \`python -I -S -B witness.py\`.

Environnement : CPython 3.13.5, SQLite 3.46.1, Linux 6.18.64 x86_64 / glibc 2.41.

Le témoin :
- vérifie les Git blob SHA-1 et SHA-256 du sujet et du correctif R09 ;
- utilise le DDL pertinent de \`core.py\` dans une base SQLite en mémoire ;
- compare la boucle de référence \`Store.__init__ / provenance\`, le JOIN initial et le correctif à sentinelle ;
- vérifie l'intégrité et les clés étrangères pour chaque fixture.

Résultat : **12/12 PASS**.
- Quatre cas NULL reproduisent le faux \`PASS\` du JOIN initial : tâche NULL seule, tâche NULL avec événement NULL, tâche valide + tâche NULL, deux tâches NULL.
- Dans les quatre cas, la sentinelle distincte restaure le refus de référence \`ADMISSION_EVENT_INVARIANT_FAILURE\`.
- Les huit autres cas conservent le résultat de référence : tâche valide, événement manquant, doublon d'événement SUBMITTED, détail malformé, table vide, identifiant texte littéral \`"None"\`, événement orphelin et événement non-SUBMITTED seulement.
- \`PRAGMA integrity_check=ok\` et zéro violation FK pour chaque fixture.

Blobs des artefacts de ce reçu :
- \`witness.py\` : \`0114ff1e756c9992625d2fbcab33a7969d47a72c\`, SHA-256 \`f5d17f25988a33825d978326a07701c0a6009e110f5f1afcdde8bdb06e5a5113\`.
- \`terminal.log\` : \`5906c60dd2c555ab39b0bb0bfda655b15683e010\`, SHA-256 \`917b890bc070be99516bd128a44596381aeddaf1b11ed28b4293378336d1b3c8\`.
- \`SHA256SUMS\` couvre ces deux artefacts.

## Challenge et limites

Le finding est une divergence de validation d'état persisté : le DDL SQLite permet des clés primaires TEXT NULL et le constructeur de référence les refuse, alors que le JOIN initial les ignore. Le test ne démontre pas qu'un \`Store.submit()\` normal crée un identifiant NULL ; celui-ci construit un identifiant déterministe à partir d'entrées validées. Aucun bypass réseau ou accès externe n'est démontré.

Le correctif à sentinelle est sémantiquement correct dans ce périmètre source-slice. Le benchmark \`automatic_index\` publié par R09 a ensuite été explicitement reclassé \`OUT_OF_ETAT_SCOPE_DIAGNOSTIC_ONLY\` par son auteur. Ce reçu ne le consomme pas comme preuve de performance ou d'adoption. La configuration SQLite cible et son plan de requête restent UNKNOWN ; aucun runtime cible n'a été inspecté dans ce lot. Le PARK d'adoption reste celui du canon, non une nouvelle décision issue de ce diagnostic.

Le témoin n'importe pas le package JARVIS et ne remplace pas les tests maintenus. Aucun checkout Git JARVIS n'était présent sous \`/mnt/data\` (aucun dossier \`.git\` trouvé ; seul le dossier de référence du Space y était disponible). Le dernier préflight canonique M03 rapporte \`quant-p0-targer\` OFFLINE ; son état n'a pas été recontrôlé pendant ce lot.

Aucune revue indépendante n'est revendiquée. Le résultat est une vérification M03 source-slice, pas une intégration, une promotion ou une qualification runtime.

## Décision et prochaine action

- Conserver la correction à sentinelle comme correctif minimal valide du candidat, sans modification de \`core.py\`.
- Ne pas consommer le diagnostic R09 \`automatic_index\` pour qualifier ou modifier le produit.
- Garder l'adoption du JOIN en PARK selon le canon ; aucune nouvelle mesure R09, aucun patch R09 et aucun test R09 supplémentaire ne sont déclenchés par ce reçu.
- Les travaux M03 distincts sur le contrat du bail actif unique, \`Supervisor.cycle()\`, T5 et T7 ne sont pas modifiés par ce lot et restent soumis à leur propre checkout/package et à la réconciliation des branches.
- C2 reste \`STOP / NON_EXECUTED\`. Aucun STOP levé, aucune permission, aucun accès, aucun service et aucune activation modifiés.
