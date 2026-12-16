# M06 — F24 current-main pin recheck and prior terminal reuse

Date : 2026-12-16

**Disposition :** `PASS_SCOPE_F24_CURRENT_MAIN_12_PIN_RECHECK` / `REUSE_PRIOR_LOCAL_TERMINAL` / `NO_REPLAY` / `PARK_F24_REAL_RESTORE_AND_PRODUCTION`.

## Canon and authorization

- Main JARVIS au contrôle : `8ffb830f906ddb19cf59442064e5e647ea2cf1fb`.
- `ETAT.md` blob : `5d932ace0004adda690087cc5acd1099d83e35fe`.
- `MANDAT.md` blob : `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md` blob : `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- AGENTS autorise un essai F24 natif unique en conteneur local isolé, sans hôte projet, archive réelle ni effet partagé, après contrôle des 12 pins ; si un terminal antérieur équivalent existe, le réutiliser. La décision OWNER ne lève pas le PARK de la restauration réelle/production.
- Reçu antérieur M06 : branche `m06/f24-local-pin-reconciliation-20261215`, reçu blob `8fc9eb6e3e37ba4128b10643319ce3b6651a3ac3`. Ce reçu a établi `REUSE_PRIOR_LOCAL_TERMINAL`, sans nouveau lancement.

## Vérification read-only des 12 pins au main actuel

Les sept sources JARVIS et le runner ont été relus directement au HEAD courant. Les cinq sources Hermes ont été relues au commit amont épinglé `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

| # | Fichier | Git blob observé | Résultat |
|---:|---|---|---|
| 1 | `tools/m06_f24_snapshot_dev.py` | `2abb73366e635973ffb1c1a8f2db3ee214bf614f` | PASS |
| 2 | `tools/m06_f24_strict_patch.py` | `09daa7cea2a75582d4ac30d497c02db098cafeef` | PASS |
| 3 | `tools/m06_f24_roundtrip_dev.py` | `938303e1a90751f4d6693e598bf98e5ae3784063` | PASS |
| 4 | `tools/m06_f24_pilot_assets/backup_subset.py` | `583897c1313acb71565bc80703c18e51175ae9cb` | PASS |
| 5 | `tools/m06_f24_pilot_assets/atomic_subset.py` | `33dea1cffbb5fbe34ccea63f73876c76640c7eae` | PASS |
| 6 | `tools/m06_f24_pilot_assets/restore_subset.py` | `97cf8c190ee5aeb9df3c5dc05a600c17d7e642c3` | PASS |
| 7 | `tools/m06_f24_pilot_assets/m06_f24_restore_guard_excerpt.py` | `6aff5c5c9e218343adba200855aec8c9d4533025` | PASS |
| 8 | `hermes_cli/backup.py` | `9a811b99d1112bf755cf1d6f16703408d71fe499` | PASS |
| 9 | `hermes_cli/backup_atomic.py` | `7fd5adf25c7b1bc7b33ed098f16e33aff63038a0` | PASS |
| 10 | `hermes_cli/backup_sqlite.py` | `b9f537e56d5aa803ece3d76f9300a42833af175a` | PASS |
| 11 | `hermes_cli/backup_restore.py` | `a11030d132351ca817f0abb7f8ca14f493e0da94` | PASS |
| 12 | `hermes_cli/backup_integrity.py` | `72b93f87117288580018fe51e48ae5d331252dcf` | PASS |

Le lanceur `tools/m06_f24_owner_pilot.py` reste également identique au blob `c8b65f2fc05e4f26b9e3bf05831db6e640db5cf2` du reçu antérieur. Résultat de contrôle : 12/12 pins exacts, plus runner inchangé.

## Terminal antérieur réutilisé — aucun rejeu

- Reçu pilote OWNER : `evidence/m06/F24_OWNER_PILOT_20261213.md`, blob `998aaa271a2737853e536eef393f5130f3d59b22`.
- Journal local : `evidence/m06/F24_OWNER_PILOT_LOCAL_20261213.log`, blob `a3924251de4e2b73e3294ec7020b1b25af99929f`.
- Le journal contient `INTEGRITE_BUNDLE=7/7`, les trois résultats attendus, `PASS_F24_SYNTHETIC_NON_DB_ROUNDTRIP=3/3` et `PILOT_OWNER_PASS=3/3`.
- Le reçu antérieur attribue l'exécution à un conteneur local Python 3.13.5 ; le runner a contrôlé les sept blobs avant compilation et exécuté les octets vérifiés. Les cinq sources Hermes étaient des pins de provenance, non des imports du runner de ce pilote.
- Équivalence au scope local synthétique non-DB : les 7 blobs exécutés et le runner n'ont pas changé ; les 5 pins Hermes concordent toujours au commit fixé. Aucun nouveau lancement n'apporterait de preuve discriminante.

## Décision et limites

- `NO_CHANGE_REQUIRED` pour le pilote local : réutiliser le terminal existant, ne pas relancer F24.
- Le résultat ne prouve ni import complet Hermes, ni restauration SQLite/DB réelle, ni chiffrement avec clé OWNER durable, ni restauration d'un projet réel, fencing/STOP natif, quiescence, anti-rollback, activation ou endurance.
- F24 production/restore réel reste `PARK`, en attente des admissions effectives M03/M05, de la clé/du stockage autorisés et des prérequis de restauration. R8 reste non admis. Aucun nouveau scratch, clé, agent GPG, service, archive réelle ou effet partagé n'a été créé.
- Aucun modèle, réseau, Oracle, Quant, projet réel, permission, coût, STOP, activation, source produit, main ou `ETAT.md` modifié.
- La présente branche est evidence-only et issue du main ci-dessus ; aucun merge, rebase ou changement de `ETAT.md`.
