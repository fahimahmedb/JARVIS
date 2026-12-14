# M01 — Diagnostic mémoire (pilote en lecture seule)

Observations archivées, pas un état temps réel ni une qualification de stabilité sous charge complète.

| Unité | InvocationID | Échantillons | Pic observé (Mio) | Plafond (Mio) | Marge (Mio) | max / oom / oom_kill | Diagnostic |
|---|---|---:|---:|---:|---:|---|---|
| jarvis-m02-model-0wpekcxf.service | 7dd396c9b3804b31815055d6d6dd1bfc | 2 | 4450.77 | 4608.00 | 157.23 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-17m9zdns.service | 55ece8ee2328428a8ca91cc25eafff04 | 2 | 4523.42 | 4608.00 | 84.58 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-jzqvvu01.service | 1537f3fd1f02499683280f0f9fc14e90 | 10 | 4608.00 | 4608.00 | 0.00 | 373 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |
| jarvis-m02-model-cf_awqju.service | 415cd5cb0a6042f6bddf07231c3c0298 | 2 | 4608.00 | 4608.00 | 0.00 | 1141 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |
| jarvis-m02-model-f4fwkch5.service | 2c2406791cf54e088954ff7a3b0ba87a | 3 | 4454.83 | 9216.00 | 4761.17 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |

## Swap — valeurs échantillonnées, pas pic de vie

| Unité | InvocationID | Maximum swap observé (octets) | Relevés usage / total | Limites observées (octets ou max) | Relevés limite / total |
|---|---|---:|---:|---|---:|
| jarvis-m02-model-0wpekcxf.service | 7dd396c9b3804b31815055d6d6dd1bfc | 0 | 2 / 2 | 0 | 2 / 2 |
| jarvis-m02-model-17m9zdns.service | 55ece8ee2328428a8ca91cc25eafff04 | 0 | 2 / 2 | 0 | 2 / 2 |
| jarvis-m02-model-jzqvvu01.service | 1537f3fd1f02499683280f0f9fc14e90 | 0 | 10 / 10 | 0 | 10 / 10 |
| jarvis-m02-model-cf_awqju.service | 415cd5cb0a6042f6bddf07231c3c0298 | 0 | 2 / 2 | 0 | 2 / 2 |
| jarvis-m02-model-f4fwkch5.service | 2c2406791cf54e088954ff7a3b0ba87a | 0 | 3 / 3 | 0 | 3 / 3 |

Un maximum échantillonné nul ne prouve pas une absence de swap entre les relevés.

## Activité mesurée entre premier et dernier relevés

| Unité | InvocationID | Fenêtre (s) | CPU-s | Throttling (s agrégées) | Lecture disque (Mio) | Refaults fichier | PSI I/O full (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| jarvis-m02-model-0wpekcxf.service | 7dd396c9b3804b31815055d6d6dd1bfc | 45.033 | 18.959 | 17.630 | 127.980 | 1943 | 8.076 |
| jarvis-m02-model-17m9zdns.service | 55ece8ee2328428a8ca91cc25eafff04 | 79.424 | 11.646 | 10.964 | 135.863 | 0 | 14.119 |
| jarvis-m02-model-jzqvvu01.service | 1537f3fd1f02499683280f0f9fc14e90 | 119.957 | 59.761 | 61.067 | 156.496 | 2194 | 1.812 |
| jarvis-m02-model-cf_awqju.service | 415cd5cb0a6042f6bddf07231c3c0298 | 64.558 | 28.089 | 28.592 | 247.082 | 29177 | 8.663 |
| jarvis-m02-model-f4fwkch5.service | 2c2406791cf54e088954ff7a3b0ba87a | 4.068 | 7.700 | 0.000 | 0.156 | 0 | 0.028 |

Fenêtres partielles : le throttling agrégé ne constitue pas un temps mural perdu. Une lecture nulle dans une fenêtre ne prouve pas une absence de contention globale. Les compteurs de tokens natifs et les phases sont nécessaires pour attribuer la latence.
Un événement max signale une rencontre du plafond, pas nécessairement un OOM.
Les compteurs ne sont pas additionnés entre échantillons. Aucun résultat agentique déduit.
qualified = false

Source exacte : [19 relevés, 5 invocations](https://github.com/fahimahmedb/JARVIS/blob/8092b34c36bc6dba00af5a477fbb4ddc69e1c353/evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl), blob `ce22ad50dd12de6dc63dbd58715d82857f94c5cd`. Code intégré [PR #29](https://github.com/fahimahmedb/JARVIS/pull/29), blob `c198c22103adfdb67903a7bd4abc71cf41fb75c4`, merge `574b538bab5f6bdb86f7290b31a6a31b22d9223d`. [Terminal de régénération brute](https://github.com/fahimahmedb/JARVIS/blob/f88c76cdc4f95f1a55f38978ca49ca5f53a664cc/evidence/oracle/m01/relay-mission-economy-20261213/post-merge-native-multisample-20261214/full-terminal.log) : archive de 54 807 octets reconstituée sans perte, SHA Git vérifié, CLI JSON et Markdown exit 0/0, sorties identiques octet pour octet au [contrôle indépendant des cinq invocations](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7708053947). Aucun nouveau relevé Oracle. Quatre invocations historiques sous contrainte coexistence, une sur ARM dédié. Les observations sont partielles, pas une comparaison algorithmique contrôlée.

**Actualisation DEV du 14 décembre 2026.** Les trois tableaux ci-dessus reproduisent les 21 lignes tabulaires de la sortie Markdown réellement exécutée sur cette même archive brute, avec `InvocationID` et sans modification des autres cellules. Le rapport historique PR #29 et son terminal restent valides pour leur version ; [PR #35](https://github.com/fahimahmedb/JARVIS/pull/35) et [PR #37](https://github.com/fahimahmedb/JARVIS/pull/37) sont intégrées en source DEV. Code composé `1bb616f6c6a6cd55fd7ea6dad94b5f5a0d3869e2` au [merge #37](https://github.com/fahimahmedb/JARVIS/commit/e108bdab25c318848ac0965dd23ab9c3efae446d) ; [preuve de compatibilité sur 54 807 octets bruts](https://github.com/fahimahmedb/JARVIS/pull/37#issuecomment-7709846188) : quatre CLI exit 0, JSON `9797aba676465877de01ff6fa7ace27786cca7fb`, Markdown `e80ba56eb76d34330ce943a39cc7d174d2059ed7`, projection exacte des tableaux `eefd0dedceb6915659ac6e05f9463e76df5b68a5`. Les validations du parseur sont renforcées ; aucun nouveau relevé physique ni changement de qualification.

## Bascule OWNER et première boucle native réelle

[Reçu de bascule](https://github.com/fahimahmedb/JARVIS/blob/39f5a60e300f5edf0a9491a1c249b3e5e3e69057/evidence/oracle/M01_OWNER_ARM_CUTOVER_20261213.log) : quant-local-model.service et quant-research-worker-v2.timer arrêtés/désactivés, hashes unit identiques, MemAvailable 8882880→11403976 Kio. [Terminal M02 dédié](https://github.com/fahimahmedb/JARVIS/blob/d00c6e9b414171df5ad04dff1cd30f4418b2e358/evidence/oracle/reuse/m02-dedicated-model-20261213/native-exclusive-arm-cold-outer.log) blob `876704a4fc8f733312dc3bd224f52d2f6146b3d4` : 2 threads, Q8/slot65536, 9 Gio, quota CPU retiré, swap0, garde OS2 Gio ; boucle outil synthétique native PASS, HTTP200×2, 67.036+17.948=84.984s d'appels, préfill13.6536 t/s, decode5.1786 t/s au premier tour, deuxième 954 tokens dont871 cache/83 frais, sortie exacte. Pas de preuve contexte >=64000 ni qualification INT. Pic M01 observé 4454.83 Mio, marge4761.17 Mio ; fenêtre4.068s/7.700 CPU-s, throttling0, max/oom0 ; min hôte sur run 6626140 Kio selon journal M02, nettoyage PASS. Rapport et compteurs calculés sur Mac facultatif PID25884, 0.057916s mesurées Python, maxrss16912384 octets, [preuve](https://github.com/fahimahmedb/JARVIS/blob/5638b633bc04a67bc16da6c3ab6b3816b7dfb688/evidence/oracle/M01_MAC_OFFLOAD_DEDICATED_20261213.log) blob e9e42ee0bf6e662756f1d08138d57c67ac4e4762. Les deux réponses sont INSUFFICIENT_CONTEXT (844 et954 tokens), aucun faux PASS 64K. Aucun nouveau modèle ni service sur Mac. AMD : ancienne résolution noms bloquée ; route privée opérateur désormais prouvée M03, authentification/trust/admission JARVIS non démontrés.


## Comptage natif léger — contexte long (13 décembre 2026)

[Reçu natif Oracle](https://github.com/fahimahmedb/JARVIS/blob/b78e4beba9c8c7170148ee10ccf050f3b1934cae/evidence/oracle/M01_VOCAB_META_TERMINAL_20261213.log) : PID834870 exit0, unité transitoire dédiée UID994/GID987, 1 Gio/0 swap/50 % CPU, root et entrées RO, aucun accès réseau hors loopback, aucune charge d'inférence. Deux tentatives initiales RED (marqueur natif absent), corrigées par niveau TRACE 4 explicitement requis par le callback llama.cpp. Native b11742 confirme 44 métadonnées et **0 tenseur**, puis "vocab only - skipping tensors". [Dériveur](../../tools/m01_gguf_vocab_metadata.py) : 5/5 tests, 10 942 866 octets de métadonnées exactes, 426 tenseurs originaux non copiés, hash dérivé a094f98ff7b263ccf3fc7ed7c9cdb09b2a970472ee605af96d1d22b89713ca8e, runtime exact inchangé.

| Lignes par section | Octets du prompt brut | Tokens bruts natifs | Durée du tokenizer |
|---:|---:|---:|---:|
| 64 | 16700 | 8226 | 1,622 s |
| 512 | 130492 | 65012 | 1,793 s |
| 504 | 128460 | 63995 | 1,775 s |

Pic noyau agrégé 146567168 octets (139,78 Mio), max/OOM/OOM kill 0, service 6,044 s, outer 6,94 s, nettoyage PASS. Seed synthétique, SHA des prompts et IDs de tokens dans le [journal](../../evidence/oracle/M01_VOCAB_META_TERMINAL_20261213.log). **Comptage brut réel, pas rendu chat avec outils ni inférence.** La fixture 504 lignes par section est un point de départ mesuré, à recalibrer sur le corps chat natif complet. L'archive ne contient pas de renderer CLI Jinja avec outils ; l'API C publique de rendu ne prend pas en charge les templates Jinja arbitraires. Utiliser le compteur natif déjà admis /v1/chat/completions/input_tokens dans le serveur M02, pas un deuxième moteur.

[Contrôle deux tours](../../tools/m01_context_fixture.py) : 27/27 tests locaux (dont 9 nouveaux depuis 18), avec compteur substitut. Compte le premier corps exact et le corps après appel/résultat d'outil, conserve historique et paramètres, vérifie les budgets de sortie déclarés, refuse arguments ambigus, perte d'historique, divergence et dépassement au second tour. Vérifier les hashes contre les corps réellement envoyés, compter à nouveau le vrai transcript avant le deuxième tour. Aucun PASS sémantique ou permission déduit. Exemple arithmétique : P1=64000, sortie1=1024, garde128, C=65536 => marge384 ; P2=64900, sortie2=512, garde128 => marge−4, donc BLOCK. Aucun seuil abaissé.

**Raccord DEV du corps compté.** [PR #33](https://github.com/fahimahmedb/JARVIS/pull/33) intégrée en source au [commit 4eb8768e](https://github.com/fahimahmedb/JARVIS/commit/4eb8768e882bb72545c77a39121072052a38404a), module `469c24918b1863a5d38f03f9c3a79b88230ed8c9`. Le helper compare le corps capturé au pin canonique indépendant et retient le SHA des octets bruts, à associer au résultat de compte **avant** chaque inférence. [Revue distincte](https://github.com/fahimahmedb/JARVIS/pull/33#issuecomment-7708877029) : égalité canonique Python, pas équivalence numérique exacte serveur (arrondi/underflow) ; le caller natif, son autorité et le contrôle effectif de la requête finale restent à démontrer. Compteurs de fixtures substitués, T-CU03 NON_EXECUTED.

Stockage ARM : PID834468 mesure libre24332636160 B, réserve20579483648 B ; marge3753152512 B. Copie 4B actuelle et overhead : marge176426739 B seulement. 9B candidat ~6,17 GB + overhead existant, déficit ~2961481677 B même en acquisition directe sans seconde copie. Inventaire limité JARVIS non-modèle ~2164174848 B (composants utiles), insuffisant même si tous étaient supprimés ; ne rien effacer, ne pas réduire réserve. PARK 9B. AMD : M03 a depuis prouvé TCP22/bannière sur les deux IP privées OWNER (PID832926), mais aucun trust hôte préexistant ni identité/admission JARVIS prouvés ; ne pas recréer ni assouplir SSH.


## Coût des missions documentaires — raccord M04 (14 décembre)

REUSE des preuves M04, pas nouvelle exécution M01 : [FIND dense](https://github.com/fahimahmedb/JARVIS/blob/f25077ca12c7e122753ece4eb983fd64cb8ecfdf/evidence/oracle/m04/relay-r3c-document-20261213/observed-projection-wall-dev-20261214/find-retained-materialization/RECEIPT.md), blob `8e370b308eedd99f2030167cd2d598edd940e384`, 524 288 lignes correspondantes, trois extraits retenus, parcours de segments 524 288 → 3 et visites logiques 33 554 432 → 192. [Chaîne Git locale](https://github.com/fahimahmedb/JARVIS/blob/fd6efb9b1b6089d37df3a6baf41ead4004cf412b/evidence/oracle/m04/relay-r3c-document-20261213/observed-projection-wall-dev-20261214/find-retained-materialization/CHAIN-RECEIPT.md), blob `008c0128aaeb785c488ff24810f7c7316a859460` : quatre sorties identiques octet pour octet, altération documentaire refusée ; garde d'autorité substituée. Blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56` intégré en source DEV par [PR #30](https://github.com/fahimahmedb/JARVIS/pull/30), relu identique sur main `3eba13a59c612eee0b14665161870ad2b6ba52d9` ; non intégré ni qualifié nativement. Ne pas additionner ces unités logiques aux réductions de parsing RG05 ni extrapoler la mesure locale unique à Oracle. Au prochain essai documentaire admis, mesurer temps complet, CPU, RSS/pic cgroup, I/O et tokens natifs à budget égal sur cette variante réellement consommée. T04 reste BLOCK, T03 NON_EXECUTED.

## Régénérer hors Oracle

Depuis un checkout JARVIS autorisé, sans dépendance autre que Python 3 :

```sh
python3 tools/m01_resource_report.py evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl
```

Ajouter `--json` pour consommer les mêmes résultats dans un autre composant. Aucun accès réseau, lancement de service ou installation. Le code `2` indique une archive invalide/incomplète ; le code `0` indique seulement que le rapport est calculable, jamais une autorisation d'inférence.

## Périmètre pilote

- **Utilisable maintenant** : consultation de cette page depuis GitHub, diagnostic d'archives synthétiques, sonde Oracle en lecture seule sur unité JARVIS exacte déjà active, contrôle de compteurs natifs archivés.
- **Expérimental** : calibration de fixture 64000 tokens via le compteur natif du corps chat ; 27 tests locaux avec compteur substitut, dont garde du budget des deux tours et comparaison contrôlée du préambule ; comptage brut natif long acquis, comptage exact chat long non exécuté. Variante mémoire à micro-batch réduit, non exécutée. Tokenizer natif vocab-only présent dans l'archive : deux tentatives arrêtées par garde de concurrence, puis unité transitoire créée mais refus systemd avant exécution (`218/CAPABILITIES`, namespace réseau non disponible pour le gestionnaire utilisateur). Cette voie utilisateur historique reste bloquée ; la nouvelle voie dédiée tensor-free a effectivement réussi sans réduction des protections. [Candidat expérimental](https://github.com/fahimahmedb/JARVIS/blob/3844607163d5b3c6b51e42348283bde2f711afc2/tools/m01_vocab_probe.py) compilé, non exécuté dans son enveloppe. Utiliser le compteur natif sur le transport M02 déjà admis pour le rendu chat exact ; ne pas relancer le chemin user-systemd refusé.
- **Non disponible** : qualification finale agentique/INT, contexte utile 64000, stabilité sous charge longue et autonomie permanente, exploitation de projets réels et fonctionnement autonome de production. Aucun changement INT01–07.

## Actualisation des outils DEV intégrés — 14 décembre 2026

Les résultats historiques ci-dessus restent attachés à leurs versions d'origine. Les outils de reprise sur main incluent désormais trois deltas distincts : [PR #41](https://github.com/fahimahmedb/JARVIS/pull/41) (merge `1fc573c6da3e84bd4c3a78ea2a6d1db7c1d11839`, `tools/m01_context_fixture.py` blob `c2e571ccd6be8ce4da541a648ae98ae5d6c9b637`) compare exactement le préambule gelé sans alias numériques Python et exige un entier strict pour le budget de sortie ; [PR #43](https://github.com/fahimahmedb/JARVIS/pull/43) (merge `fd0a4b7b41c5283ae3761db6351e0979bddf0ea4`, `tools/m01_context_accounting.py` blob `f2b8667124f32f1c7d41c69c6ca197f0e7837395`) renforce seulement le parseur CLI (clés dupliquées et nombres non finis refusés), sans changement de `inspect_chat`. Les compteurs de fixture restent substitués. La limite d'équivalence numérique du pin brut demeure : conserver le compte du retour original, le pin du corps compté et vérifier le corps final avant émission dans le caller existant effectivement admis ([raccord transverse DEV](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7710505059)). T-CU03 NON_EXECUTED.

[PR #46](https://github.com/fahimahmedb/JARVIS/pull/46) (merge `74e28c0633b848642ee94a4c5d2e0ffbea7deb3a`, `tools/m01_mission_timing.py` blob `81d557b574e40400064b74b05b1d91d49113bde4`) impose que `model_child` soit directement sous `transient_execution`. Les 17 tests DEV historiques sont distincts du [contrôle post-intégration](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7711345309) : quatre journaux Oracle complets épinglés, 16 CLI anciennes/nouvelles, huit triplets (code de sortie, stdout, stderr) identiques. [Reproducteur](../../evidence/oracle/reuse/m01-20261214-mission-topology/post-merge/regression.py) et [journal exact](../../evidence/oracle/reuse/m01-20261214-mission-topology/post-merge/regression.log). Depuis le checkout, `python3 tools/m01_mission_timing.py <archive> --expected-blob <pin>` est une analyse hors ligne ; exit 0 signifie archive calculable, non succès de mission (voir `route_exit`), exit 2 refus, exit 3 rapport partiel avec option explicite `--allow-partial-failed` et pin, enfants non terminés UNKNOWN. Aucune nouvelle mesure physique, qualification native, admission ou modification des seuils.

## Raccord des mesures partielles aux phases — 14 décembre 2026

[Reçu de jointure et contraste direct](../../evidence/oracle/m01/phase-identity-20261214/RECEIPT.md) : sur 21 journaux outer historiques inspectés, 4/5 groupes cgroup (17/19 relevés) rejoignent une archive par nom d'unité **et** InvocationID exacts. Deux relevés compact restent indépendants, non attribués à une mission faute d'ID externe. Fenêtres partielles : mmap traverse la fin de model_child; cold dédié ne couvre que 4,068 s entre relevés dans model_child de 115,475 s. Aucun coût de mission complète déduit des CPU-s de ces fenêtres. Le journal direct affiche route_exit 0 avec deux terminaux enfants absents; deux exécutions CLI sur source/archive exactes le refusent (exit2, stdout vide) même avec l'option partielle. Ne pas transformer le code de l'enveloppe en succès de mission. Aucun changement de code, seuil ou qualification native.

**Complément d'archives (sans remplacement du corpus historique).** [Six instantanés supplémentaires](../../evidence/oracle/m01/phase-identity-20261214/supplement/RECEIPT.md) portent la composition de travail à 25 relevés / 9 invocations, dont 20/25 et 6/9 attribués exactement aux journaux outer. [Contrôle I/O complémentaire](../../evidence/oracle/m01/phase-identity-20261214/supplement/IO-RECEIPT.md) : les 25 relevés contiennent le même device `8:0`, les 96 comparaisons adjacentes des six compteurs I/O sont non décroissantes ; quatre groupes mono-relevé n'ont aucun delta mesurable. Sur l'invocation dédiée cold, le nouveau premier relevé élargit la fenêtre de 4,068 à 15,334 s dans `hermes_dev` ; lectures 163 840 → 2 666 496 octets, écritures 5 758 976 → 23 425 024 octets, refaults fichier 0 → 32. Les bornes de compact et ses deltas restent identiques, attribution outer UNKNOWN. Le contraste change seulement la couverture d'observation, pas les paramètres ni une mesure comparative du modèle. Aucune conclusion de coût complet, de stabilité native, de gain algorithmique ni de T-CU03 ; pas de hausse de réserve demandée.

Cette page est un résultat DEV consultable, pas un nouveau registre d'état. Le canon opérationnel reste [ETAT.md](../../ETAT.md).
