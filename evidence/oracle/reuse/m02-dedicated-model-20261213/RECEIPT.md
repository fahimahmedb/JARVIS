# M02 — reçu d'exécution Oracle : voie Qwen dédiée (2026-12-13)

## Verdict borné et reprise
**PASS_SCOPE_M02_DEDICATED_QWEN_LOCAL_CHAT_8K** et **PASS_OWN_TRANSIENT_CLEANUP**, code final 0. Exécuté par l'assistant d'exécution avec l'OWNER dans le chat, pas par le coordinateur ni par un reviewer indépendant. Cette livraison démontre le chemin modèle isolé réellement fonctionnel, et une coexistence ponctuelle sans arrêt volontaire du service Quant. Elle ne démontre ni le contrat M02 entier, ni C2/proof, ni Hermes+Qwen, ni les exigences INT01–INT07, ni un contexte rempli à 8192 tokens, ni l'absence de toute dégradation Quant. BLOCK_REAL_M02 reste ouvert. Le coordinateur doit réceptionner ces pièces et reprendre au raccordement Hermes+Qwen/C2/proof avec le collecteur original, dans le périmètre admis, sans rejouer les acquis. Pas de promotion, de sélection persistante, de service H24 ni d'activation.

## Identités exactes
- Hôte quant-p0-targer, aarch64, OCI VM.Standard.A1.Flex 2 OCPU/12 Go. PID de lancement 819798 ; unité jarvis-m02-model-g96mo7r3.service, éphémère. Identité jarvis-qual UID/GID 994/987. Horloge serveur UTC : lancement 13:02:49, fin environ 13:07:53.
- Script exécuté : `/tmp/jarvis-m02-fix-64u8aHKD/m02.py`. Copie exacte conservée après le test dans `/var/tmp/jarvis-m02-evidence-w3bffwvj/m02.py`, root:root mode 0600, SHA256 `d794b0bf649442f08298b463c24e0157387de3ab4b746e33f6ef507af5825940` recontrôlé PID819949. Respect de l'instruction canonique : pas de publication du script dans Git. /var/tmp n'est pas une garantie de rétention perpétuelle ; préserver les octets lors d'une reprise autorisée.
- Qwen3.5-4B-Q4_K_M.gguf : 3032091584 octets, SHA256 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`. Runtime tar.gz : 14054733 octets, SHA256 `263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e`. Deux pins effectivement vérifiés sous l'identité dédiée. Réutilisation des artefacts historiques JARVIS déjà présents ; aucun téléchargement ni nouvelle ressource.
- llama.cpp 0.7.0-dev b11742, commit affiché 4c3c5810f. Alias jarvis-qwen35-4b ; port 8081 uniquement loopback dans namespace réseau privé ; contexte 8192, un slot et un thread.

## Chronologie RED → GREEN (aucun rejeu demandé)
| PID | Résultat et action |
|---|---|
| 17531 (Mac) | Patch instrumentation fourni par OWNER/Grok appliqué à m02.py dans copie temporaire, compilation PASS, transfert Oracle. SHA256 2e536b4c2e0e4f1d64bc71bee0f55bdca816456918ba6c354f82117906103dc0. |
| 818966 | DISK_RESERVE exit50. Réserve non abaissée. |
| 819137 | Sur demande OWNER : nettoyage ciblé du résidu m02-input-_325zf55 (deux copies, SHA256 identiques aux originaux vérifiés) et cache APT ; 3,171 Go libérés, 24457023488 octets libres contre 24156209421 requis, marge 300814067 ; service Quant actif. Aucun original supprimé. |
| 819156 | Isolation et pins PASS, RUNTIME_BINARY exit41 ; nettoyage PASS. Preuve /var/tmp/jarvis-m02-evidence-i02labpj. |
| 819301 | Contre-épreuve sous jarvis-qual : /run monté noexec, X_OK False ; /var/tmp X_OK True. |
| 819346 | Correction minimale de l'enveloppe : dir="/run" → dir="/var/tmp" pour mkdtemp jarvis-m02-isolation-. SHA256 22187cb0deda0cc53ee2ca466299a4fb67ba701a8760ca3296731c962418686f. Extraction et version b11742 PASS, lancement RED sur --no-mmap (argument invalide), exit41. Preuve /var/tmp/jarvis-m02-evidence-azwg3jh2. Pas de remount ni suppression de noexec. |
| 819645 | Aide du binaire exact consultée (PID819608/819627) : remplacement de --no-mmap par --load-mode none, SHA256 fee5c641cfc69dc8425b70544eb6e2ae43b00ae1875c17fbe9d8a7b810974d60. Chargement engagé, MODEL_READY_TIMEOUT après 70 s, exit41, nettoyage PASS. Preuve /var/tmp/jarvis-m02-evidence-_k1ds1qx. |
| 819798 | OWNER demande d'augmenter largement les délais. Cinq modifications coordonnées : startup 70→600 s ; HTTP completion 55→300 s ; enfant 155→1200 s ; RuntimeMaxSec 180→1260 s ; garde extérieure 195→1290 s. Ce changement élargit explicitement la borne temporelle de cette exécution, ne doit pas être assimilé à un contrat gelé inchangé ni à une admission universelle. Compilation PASS, lancement réel, résultat GREEN. |

Limites conservées : MemoryMax 4608M, swap 0, CPUQuota 50%, TasksMax 24, NOFILE 128, Nice 19, IO idle/weight1, garde mémoire hôte 2 GiB et taille des logs, RootDirectory neuf, montages lecture seule hors scratch, PrivateNetwork/IPC/Devices/Mounts, NoNewPrivileges, capacités vides, restriction namespaces et familles d'adresses. Pas de stop Quant, modification de son service ou accès à ses données ; contrôle de statut seul observé après exécution. Le déplacement local de l'enveloppe et l'allongement des limites temporelles sont à réceptionner explicitement, pas à généraliser.

## Mesures et preuves réelles du run GREEN
- Préflight PASS, mémoire hôte avant 8913200 Kio, min 5190928 Kio, après 8884312 Kio.
- PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION ; identité, namespaces, refus d'accès synthétiques, loopback seul, cgroups contrôlés.
- PASS_PIN 2/2 ; RUNTIME_VERSION 0 ; startup environ 60,48 s ; PASS_MODEL_HEALTH_LOCAL ; PASS_MODEL_LOOPBACK_LISTENER.
- Prompt synthétique exact : Reply with exactly OK. No explanation. Réponse brute content=OK, finish_reason=stop, model=jarvis-qwen35-4b, HTTP 200 contrôlé par le script ; 20 tokens prompt, 2 completion ; 6,425 s aller-retour, 3,45 tokens/s prompt et 1,61 tokens/s génération sur cet échantillon minuscule (pas benchmark représentatif).
- Service runtime 105,826 s, durée mur globale mesurée par timestamps monotoniques ~304,1 s. Memory peak systemd imprimé 1,5M en fin d'unité : ne pas interpréter comme pic réel de l'inférence ; mesure hôte ci-dessus disponible.
- PASS_SCOPE_M02_DEDICATED_QWEN_LOCAL_CHAT_8K ; OWN_MODEL_PROCESS_EXIT 0 ; unité inactive/dead/not-found ; MODEL_LOG_PRESERVED True ; PASS_OWN_TRANSIENT_CLEANUP ; M02_MODEL_ROUTE_EXIT 0. Aucun résidu m02-input observé après la fin. quant-local-model.service active au contrôle PID819911. Avertissement API key absente/CORS du moteur : confinement loopback privé testé, pas d'autorisation d'exposition réseau.
- Aucun achat, upgrade, nouvelle instance ou téléchargement réalisé ; coût additionnel engagé 0 €, facture globale non vérifiée.

## Archives originales
Répertoire source Oracle : `/var/tmp/jarvis-m02-evidence-w3bffwvj`. Trois fichiers originaux publiés sur le dépôt privé, relus en base64 et comparés octet pour octet après écriture (3/3).
| Fichier | Octets | SHA256 | Blob Git |
|---|---:|---|---|
| [outer.log](outer.log) | 8620 | df9c7c17be22101fd7300029e3cc386ea29f6e72b95cec87630a04a9235a7d6b | 48952f48c436dbdeef7927af5134b4a540215c50 |
| [unit-output.txt](unit-output.txt) | 5917 | 6dd392daf64040e667f6aeb61e88aa6c059b08c0b9e8150a4853a4fd3c7e6275 | 7e9f308771d0d508b376789a3e350ccf0c6ed91f |
| [model.log](model.log) | 1922 | 06db524ad997cbe39ca0064023f444131593fc3f5022a79e48bee9b766b3fc8f | 839977f9cfbedd23a08f0900708df06f0b9c883a |

Commits d'archivage : aa9f40bca946c52350a427ccc4c3df1d7c35593a, 9eba1da8279e3a2289999c30a27778770fd9d609, 19efc353f0c62000795525e5eb972f73bd72b78c. Journaux RED intermédiaires référencés sur Oracle, non archivés dans ce lot ; disponibilité future inconnue. Pas d'attribution à un reviewer indépendant.

## Décisions pour le coordinateur
- Chemin dédié : preuve positive désormais disponible ; ancien BLOCK_M02_DEDICATED_MODEL_PATH_NOT_PROVEN supersédé sur cette voie exacte transitoire, sous réserve de réception.
- Coexistence : observation positive bornée, pas de garantie de non-impact économique/runtime Quant. Réévaluer BLOCK_M02_MODEL_COEXISTENCE_NOT_PROVEN selon le contrat, ne pas annoncer un PASS plus large.
- BLOCK_REAL_M02 maintenu : joindre le venv Hermes déjà qualifié et le moteur local dans une enveloppe admise ; exécuter C2/proof avec capture indépendante détachée et collecteur QA original. Ne pas substituer ce simple chat synthétique aux tests de raisonnement, outils, preuve, compétence senior ou contexte plein. Pas de relance du test modèle seul sauf contradiction matérielle. Reprendre le contrat et les extensions INT01–INT07 existants.
