# M04 — correction du départ GET après échéance observée (DEV, 14 décembre 2026)

Reprise OWNER après #7706198662 : le commit 77fa81e55abaca3cb7c863a47ab5e39dd73374ac déjà livré par le tour précédent (OPTIMIZED-MULTIPATH-RECEIPT.md 680ababb9a9e3fb3cb2bbc517fcdec4cd1fe19dc, journal 567b68b677cc34da600dc5594e86c632b1973620) est conservé. Pas de rejeu du lot multi-chemins, de #7704729178, #7703492404, #7701323132 ou des campagnes historiques. Main observé 0d0582ac632409642476a6ddd9a98035fb183756, AGENTS 12397a638d28a5cbabcb914bbc6f001ba709659b. M04 seul périmètre, pas T03/T04/C2/R4/hôte/secret/réseau.

## Contradiction et correction minimale

Le transport GhReadOnlyGet exact (jarvis/github_document.py blob 222358327cd8f796a91a9e3cd3efea2c7bf838fd) réserve un appel sous verrou, calcule deadline=min(now+timeout, wall_deadline), puis vérifie de nouveau is_running. Si ce second contrôle autorise l'action mais a consommé le temps disponible, Popen est encore appelé. Le refus GH_GET_TIMEOUT arrive après le départ du processus. Cette fenêtre est distincte du pré/postcontrôle de l'échéance **de mission** M03 #7701323132 : le transport conserve ses propres limites, potentiellement plus courtes. Le test cumulatif M04 #7701520442 et celui M03 ont des portées différentes et restent acquis.

REPAIR : ajout de deux lignes exécutables (et deux commentaires) entre la seconde vérification de garde et Popen : if time.monotonic()>=deadline: raise Refusal("GH_GET_TIMEOUT"). Candidat exact 468d24a94b6ed141948de29dc3d2732db7948b17 (13940 octets), contre baseline 222358327cd8f796a91a9e3cd3efea2c7bf838fd (13706 octets). Garde et refus prioritaires inchangés, réservation déjà débitée non remboursée, aucune réinitialisation du délai, aucun changement endpoint, credential, autorité, plafond, contrôle de blob, lecture, budget, cache, protocole ou dépendance. Ne prétend pas résoudre la course OS entre vérification et création effective du processus, préempter une garde bloquante ou imposer une échéance de parsing/projection/cleanup : protection de l'expiration effectivement constatée avant tentative de départ.

## Exécutions primaires

Python 3.13.5, conteneur local isolé, python -I -B. Script test_m04_pre_spawn_deadline.py 8638c3532d8d259a22692e3e8d5eb0d5bf97e09e (7947 octets). Baseline complète et candidat complet byte-pinned, dépendances exactes core.py (préfixe 1818 B 76fe599561f0851e8a6d5b000351993bc285b878), model.py (850 B 1f5a3400e000b6f82f0b2fe34ac5795327ada287), memory.py (8931 B 2d42abdd3ebac3e59a817337751dfb36531f7a57), découpes historiques de #7701520442, __init__.py vide. Première copie du fichier source fusionnait deux lignes d'arguments (écart 15 B), refusée au hash et réparée avant toute exécution. Le script compare le sujet à la transformation exacte avant import.

RED PID500, 5 tests en 0.661s, exit1 (3 échecs attendus), journal e174e68fe17d4f89c736b44c66f64f00385ffe8d. GREEN PID525, 5/5 en 0.640s, exit0 et enveloppe 0, journal bfbbd5bcf09787e8098667ae8626f7d777ece6da. Journaux, test et source candidat vérifiés par hash Git local et blobs distants concordants.

| Cas | Baseline | Candidat |
|---|---|---|
| Délai wall franchi dans la garde, horloge déterministe | 1 enfant PID513, timeout tardif | 0 enfant, timeout avant départ |
| Égalité exacte au timeout individuel, horloge déterministe | 1 enfant PID511, timeout tardif | 0 enfant, timeout avant départ |
| Garde lente et vraie horloge monotone | 1 enfant PID512 après expiration | 0 enfant |
| Départ nominal avant échéance, puis appel expiré | PID510, un seul départ nominal | PID535, un seul départ nominal |
| Révocation à échéance et deuxième demande | Refus prioritaire sticky, 0 enfant | Identique |

Instrumentation Popen appelle réellement subprocess.Popen, ne remplace pas le processus. Enfants locaux /bin/sh synthétiques, GET simulé, token sentinelle synthétique, garde factice ; deux contrastes avec horloge contrôlée et un contraste avec time.monotonic réelle. Le banc vérifie le PID disparu, stdout fermé, compteur restant 2 sur 3 après réservation, délai global non renouvelé. 3 départs tardifs réels évités dans les contrastes locaux, aucun GET réseau, vrai PAT, SDK, modèle, Oracle, ou STOP distribué. Pas de claim d'équivalence exhaustive ni revue indépendante. Ni temps du banc ni temps de garde simulé ne sont des mesures Oracle.

Reproduction uniquement en scratch privé : copier le script à la racine du scratch, la baseline complète de 77fa81e55abaca3cb7c863a47ab5e39dd73374ac dans baseline/github_document.py, les trois préfixes exacts (core avant def read_fixture, model avant def candidates_checked, memory avant @dataclass(frozen=True) suivi de class SourceTask) dans jarvis/, __init__.py vide. Copier baseline dans jarvis/github_document.py, python -I -B test_m04_pre_spawn_deadline.py baseline (RED attendu) ; remplacer ensuite par le candidat 468d24a94b6ed141948de29dc3d2732db7948b17, même commande avec candidate (GREEN). Ne pas rejouer sans delta. Aucun changement de seuil ou délai admis.

## Consommation

Candidat DEV M04 : utiliser ce transport corrigé lors de la prochaine composition réellement admissible, le contrôleur 0ba9a83d3bdc655f5b3603d786f6dd0321d448a6 et le couple RG05 optimisé restent inchangés. M03 conserve son pré/postcontrôle de mission et son autorité réelle ; M01 reçoit la distinction entre réservation d'appel, création de processus et délai wall/mission. Le nouveau contrôle ne constitue pas un nouveau mécanisme de preuve ni une admission. T04 reste BLOCK_REAL_M04_ADMISSION ; T03 NON_EXECUTED ; IA01–07/N4/N5 non démontrés. Ne pas utiliser un test DEV ou une lecture du connecteur de développement comme preuve de permission native. Aucune activation, fusion, augmentation de droits ou coût.
