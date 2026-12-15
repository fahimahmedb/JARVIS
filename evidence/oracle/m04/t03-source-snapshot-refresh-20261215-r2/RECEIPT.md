# M04 — revalidation du snapshot source T03 L06/F14 (r2)

**Verdict :** `PASS_SCOPE_M04_T03_SOURCE_SNAPSHOT_REFRESH_ONLY`  
**Date :** 2026-12-15  
**Nature :** préparation documentaire en lecture seule. Aucun lancement de mission.

## Portée

Rafraîchir les sept sources déjà retenues pour le scénario T03 L06/F14 après évolution de `main`. Le scénario préexistant est celui référencé dans le reçu d'entrée T03 #7685151402 : analyse L06/F14. Ce reçu ne crée aucun gate ni oracle public.

Ce lot ne lit pas la référence protégée, ne modifie pas son contenu, ne lance pas T03, ne réalise aucune admission T04 et ne touche aucun projet réel.

## Canon vérifié

- Dépôt : `fahimahmedb/JARVIS`
- HEAD `main` observé : `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`
- Comparaison `90fedf852c8f2b9677f9e91a3e204f635601d000..ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8` : 1 commit, seul `ETAT.md` modifié (+1/-0).
- Comparaison `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8..main` : identique (0 ahead / 0 behind).
- Snapshot T03 antérieur : main `35df420162fe4d9c6a5890a8f87c37f2ab6666d8`, reçu de préparation T03 #7719283482.
- Le premier reçu de cette reprise, branche `m04/t03-source-snapshot-refresh-20261215` / commit `4380cf36dc382d026181449e3b6df1952ed02470`, décrivait correctement le snapshot au HEAD `90fedf...` mais est supersédé pour l'usage courant par le présent r2.

## Sources exactes au HEAD courant

Les SHA Git des sept blobs ont été recalculés localement sur les octets UTF-8 et correspondent tous aux SHA retournés par GitHub.

| Source | Blob Git courant | Octets UTF-8 | Segments |
|---|---|---:|---:|
| `MANDAT.md` | `7e70cc8ad2c11bf31135ba49f27c8f24862b2224` | 9 306 | 1 |
| `ROADMAP.md` | `5acf037462fd33c29af5c11c6bb14769a6a65a80` | 9 702 | 1 |
| `ETAT.md` | `4138c729f6425c6a50bc45125850cb851a15a213` | 211 456 | 13 |
| `docs/oracle/reuse/CAPABILITES.md` | `292b90a097f14dd2f5811b6e38d1507a2f32f4c2` | 13 688 | 1 |
| `docs/lot-06/03_SFD.md` | `a870ee27a87c52ef059841e33320a7b4b483a857` | 1 219 | 1 |
| `evidence/lot-06/DELIVERY.md` | `01998dc3f3549690076524bd1a617465b5f13f19` | 559 | 1 |
| `evidence/lot-06/tests-focused.log` | `2dba354fc995cfc58b8f44f3fd752fc71442d236` | 565 | 1 |

**Total : 7 sources, 246 495 octets, 19 segments.**

### Delta depuis le snapshot T03 antérieur

Six blobs sur sept sont inchangés. Seul `ETAT.md` a changé :

- Ancien blob : `8a86af048d39bd94414b5ce3d1dfda5c2af7b58b`, 183 581 octets, 12 segments.
- Nouveau blob : `4138c729f6425c6a50bc45125850cb851a15a213`, 211 456 octets, 13 segments.
- Delta : +27 875 octets et +1 segment.
- Total précédent : 218 620 octets / 18 segments ; total courant : 246 495 / 19.

Depuis le snapshot intermédiaire r1 au HEAD `90fedf...`, `ETAT.md` a encore progressé de 885 octets (blob `00a4843f9af3c62c706ceee9cc99b589d747d1dc` → `4138c729f6425c6a50bc45125850cb851a15a213`). Les six autres pins restent identiques. Le reçu r1 est conservé comme photographie historique, pas comme snapshot courant.

## Contrat de lecture relu

Pins du code courant, également rehashés localement et concordants avec GitHub :

- `jarvis/core.py` : `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601` ; `MAX_BYTES = 1 MiB`, validation des noms de chemins.
- `jarvis/memory.py` : `74fe8113f3512d58450d3342d33ed8cdaebd8d56` ; `DocumentGrant` accepte 1 à 20 sources, segments de 16 384 octets, maximum calculé de 65 segments par document.
- `jarvis/hermes_document.py` : `e77afaed5b0722eb708af82a577d1851cda19d8b` ; `find_many` accepte 1 à 4 littéraux distincts. La sortie distingue `controller_coverage=COMPLETE_VERIFIED` de `model_coverage=EXCERPTS_ONLY`.

Les sept chemins passent la validation de nom et le nombre de sources (7) reste inférieur à la limite du grant (20). Chaque source reste sous 1 MiB ; le plus grand document (`ETAT.md`) utilise 13 segments, sous le maximum de 65.

## Challenge de frontière UTF-8 réellement exécuté

Reproduction du découpage de `pinned_document_from_bytes` à partir du code source épinglé, sur le lot r1 :

1. Fixture de 16 436 octets avec un caractère `€` coupant la frontière de 16 384 octets : 2 segments, premier segment ramené à 16 383 octets ; chaque segment reste UTF-8 valide et la concaténation restitue exactement l'entrée.
2. Fixture valide de 1 048 575 octets (caractères UTF-8 de trois octets) : 65 segments, taille maximale 16 383 octets ; tous les segments restent valides et la concaténation est exacte. Le maximum déclaré de 65 n'est donc pas dépassé à la borne.

Ces deux résultats sont réutilisés sans rejeu : les trois modules de contrat sont restés aux mêmes blobs entre r1 et r2. Contrôles de l'implémentation locale SHA-1 : vecteur `abc` et Git empty-blob conformes ; 10/10 SHA Git recalculés après le dernier avancement de `main` (7 sources + 3 modules de contrat) égaux aux blobs GitHub.

## Limites et statut conservés

- `T03 = NON_EXECUTED`.
- `T04 = BLOCK_REAL_M04_ADMISSION`.
- La référence indépendante M06 n'a pas été ouverte. M06 seul peut attester/rebinder cette référence au snapshot finalement admis, sans divulguer son contenu ni ses réponses attendues.
- Aucun contrôleur runtime admis, credential réel, transport live, modèle, projet réel, service, ressource Oracle/Quant ou effet partagé utilisé.
- Aucun seuil, grant, permission, STOP ou critère modifié.
- Aucun changement de `main`, `ETAT.md`, code produit, PR93 ou PR86 dans ce lot.

## Prochain geste

Après attestation/rebinding M06 de sa référence sur le snapshot final, reprendre uniquement lorsque l'admission T04 du contrôleur indépendant, de la garde M03/STOP, de l'identité read-only et du transport est réellement prouvée. Alors seulement exécuter T03 selon le scénario existant, sans révéler la référence à l'agent.

---

Reçu evidence-only ; il ne vaut ni admission, ni qualification de mission, ni promotion.


## Addendum — blocker de couverture du lecteur (réutilisation, sans rejeu)

Le rafraîchissement des sources ne lève pas le blocage distinct déjà établi par M04 au commentaire [#7737519724](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7737519724) : `BLOCK_M04_SOURCE_READER_COMPATIBILITY`.

Le contrat courant vérifie le blob complet côté contrôleur (`controller_coverage=COMPLETE_VERIFIED)) mais annonce `model_coverage=EXCERPTS_ONLY`. `find/find_many` ne renvoient que jusqu'à trois dernières lignes par littéral ; `find_many` accepte au plus quatre littéraux ; `PAGE` ne fournit qu'un index à la fois et doit être demandé explicitement. Aucun reçu existant ne démontre que le modèle a parcouru toutes les pages ni qu'il a découvert une contradiction non anticipée. Le témoin `BLOCK_LATE` prouve seulement la récupération du signal lorsqu'il est explicitement demandé.

Ce constat est réutilisé sans refaire les tests ni changer BA §244. Le snapshot r2 est une préparation d'entrée, pas une preuve de couverture sémantique du modèle.

- `BLOCK_M04_SOURCE_READER_COMPATIBILITY` reste ouvert.
- `T03 = NON_EXECUTED`.
- `T04 = BLOCK_REAL_M04_ADMISSION`.
- La référence indépendante M06 reste non ouverte ; M06 seul peut l'attester/rebinder au snapshot r2 sans révéler son contenu.
- Aucun patch, test supplémentaire, runtime, modèle, credential, accès projet, permission, coût, STOP ou effet partagé n'est ajouté par cet addendum.
