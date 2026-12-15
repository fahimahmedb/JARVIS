# M06 — F24 local owner-pilot pin reconciliation

Date : 2026-12-15  
Statut : `PASS_SCOPE_M06_F24_LOCAL_PIN_RECONCILIATION / REUSE_PRIOR_LOCAL_TERMINAL / NO_REPLAY`

## Décision appliquée

AGENTS.md autorise une seule exécution F24 native sur conteneur local isolé, sans hôte projet, archive réelle ni effet partagé, après vérification des 12 pins ; si un terminal antérieur équivalent existe, le réutiliser. La vérification actuelle établit que le terminal local déjà publié est équivalent pour le scope du pilote synthétique. Aucun nouveau lancement n'a été effectué.

## État canonique et 12 pins

Main JARVIS au contrôle : `8e116f53d2c149acfb7e384b2e7a4f5afac99a83`.

Les sept pins M06 que le runner vérifie avant compilation correspondent exactement aux blobs courants de main :

1. `tools/m06_f24_snapshot_dev.py` — `2abb73366e635973ffb1c1a8f2db3ee214bf614f`
2. `tools/m06_f24_strict_patch.py` — `09daa7cea2a75582d4ac30d497c02db098cafeef`
3. `tools/m06_f24_roundtrip_dev.py` — `938303e1a90751f4d6693e598bf98e5ae3784063`
4. `tools/m06_f24_pilot_assets/backup_subset.py` — `583897c1313acb71565bc80703c18e51175ae9cb`
5. `tools/m06_f24_pilot_assets/atomic_subset.py` — `33dea1cffbb5fbe34ccea63f73876c76640c7eae`
6. `tools/m06_f24_pilot_assets/restore_subset.py` — `97cf8c190ee5aeb9df3c5dc05a600c17d7e642c3`
7. `tools/m06_f24_pilot_assets/m06_f24_restore_guard_excerpt.py` — `6aff5c5c9e218343adba200855aec8c9d4533025`

Les cinq sources Hermes natives sont également exactes au commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64` de `NousResearch/hermes-agent` :

8. `hermes_cli/backup.py` — `9a811b99d1112bf755cf1d6f16703408d71fe499`
9. `hermes_cli/backup_atomic.py` — `7fd5adf25c7b1bc7b33ed098f16e33aff63038a0`
10. `hermes_cli/backup_sqlite.py` — `b9f537e56d5aa803ece3d76f9300a42833af175a`
11. `hermes_cli/backup_restore.py` — `a11030d132351ca817f0abb7f8ca14f493e0da94`
12. `hermes_cli/backup_integrity.py` — `72b93f87117288580018fe51e48ae5d331252dcf`

Résultat : 12/12 pins exacts. Le runner lui-même reste au blob `c8b65f2fc05e4f26b9e3bf05831db6e640db5cf2`, identique au reçu OWNER.

## Terminal antérieur réutilisé

- Reçu : `evidence/m06/F24_OWNER_PILOT_20261213.md`, blob `998aaa271a2737853e536eef393f5130f3d59b22`.
- Journal local : `evidence/m06/F24_OWNER_PILOT_LOCAL_20261213.log`, blob `a3924251de4e2b73e3294ec7020b1b25af99929f`.
- Le journal contient `INTEGRITE_BUNDLE=7/7`, les trois résultats attendus, `PASS_F24_SYNTHETIC_NON_DB_ROUNDTRIP=3/3` et `PILOT_OWNER_PASS=3/3`.
- Le reçu situe l'exécution sur conteneur local Python 3.13.5 ; le runner a contrôlé les sept blobs avant compilation et exécuté les octets vérifiés. Les cinq sources Hermes sont des pins de provenance, non des imports du runner de ce pilote.

**Décision :** `REUSE_PRIOR_LOCAL_TERMINAL`. Le code et les sept pins d'exécution n'ont pas changé ; les cinq sources Hermes épinglées concordent. Un nouveau run ne fournirait aucune preuve discriminante supplémentaire et serait un rejeu inutile.

## Limites conservées

Ce résultat reste un pilote local synthétique non-DB. Il ne prouve pas l'import complet Hermes, la restauration SQLite/DB réelle, le chiffrement avec clé OWNER durable, la restauration d'un projet réel, le fencing/STOP natif, la quiescence, l'anti-rollback, l'activation ou l'endurance. F24 production/restore réel et R8 restent non admis. Aucun scratch, clé, agent GPG ou service n'a été créé dans cette revue, puisqu'aucun run n'a été lancé. Aucun coût additionnel ni effet partagé.

Prochaine action F24 réelle uniquement après admissions effectives M03/M05, clé/stockage autorisés et prérequis de restauration ; ne pas relancer le pilote local équivalent.
