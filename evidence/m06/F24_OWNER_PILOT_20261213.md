# M06 — F24 pilote OWNER local — 2026-12-13

**PASS_SCOPE_F24_OWNER_PILOT_SYNTHETIC_LOCAL.** Autorité : demande OWNER de mise à disposition progressive, MANDAT.md blob 55ff448506678709e2d5e22d5dba6698554330c6 (pilote fixtures uniquement), AGENTS.md 43d5ec29464ba0d90e0d25d14af68e21d2c3368e. Pas une admission des projets réels, du runtime Oracle actif ou de la recette globale.

## Utilisation
Depuis la racine d'un checkout JARVIS contenant cette livraison, sous Python 3.11+ POSIX (Linux/Python 3.13.5 effectivement testé, Mac non testé) :

```sh
python3 -I -B tools/m06_f24_owner_pilot.py
python3 -I -B tools/m06_f24_owner_pilot.py --scenario recuperation
```

Scénarios : all (défaut), nominal, recuperation, corruption. Attendre un verdict PILOT_OWNER_PASS=3/3 ou 1/1 et exit0. Le False attendu dans le scénario corruption signifie refus avant l'appel natif. Les warnings de copie sont des fautes injectées. Aucun accès réseau, installation, service, modèle, sudo, secret ou projet réel requis. Utilisation locale à la demande ; fichiers temporaires. Pas d'accès iPhone ni d'autonomie H24.

## Réemploi et identités
- Capture et patch existants : 2abb73366e635973ffb1c1a8f2db3ee214bf614f et 09daa7cea2a75582d4ac30d497c02db098cafeef. Roundtrip c7641c27f51e5d677c217d9b529441426c59b528 refactorisé en run_roundtrip + choix de scénario, nouveau blob 938303e1a90751f4d6693e598bf98e5ae3784063. Le résultat Oracle PID824719 historique concerne le blob précédent, pas le refactor.
- Lanceur tools/m06_f24_owner_pilot.py blob c8b65f2fc05e4f26b9e3bf05831db6e640db5cf2. Vérifie les sept blobs avant compilation et exécute les octets déjà vérifiés, refuse mode Python -O, arguments hors scénarios et chemins composants non canoniques.
- Assets dérivés pour distribution hors ligne, pas second moteur : backup_subset 583897c1313acb71565bc80703c18e51175ae9cb, atomic_subset 33dea1cffbb5fbe34ccea63f73876c76640c7eae, restore_subset 97cf8c190ee5aeb9df3c5dc05a600c17d7e642c3, guard excerpt 6aff5c5c9e218343adba200855aec8c9d4533025 (préfixe exact du garde M06 ed0507e13c7448440540e85f412028e767fc2dcf). Blobs des extraits créés directement depuis les sources canoniques et comparés aux fichiers locaux. Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64, backup.py 9a811b99d1112bf755cf1d6f16703408d71fe499, backup_atomic.py 7fd5adf25c7b1bc7b33ed098f16e33aff63038a0, backup_restore.py a11030d132351ca817f0abb7f8ca14f493e0da94. Licence MIT originale 6dd14de3f2831fa3022aaa0ac8012d103cf18fd4, aucun OAuth inclus.
- Candidat généré sur extrait SHA256 52df7a28d51bbbcd077fac095dccb456485890c005731aafe9cd4e074f2acd6a. Ne pas confondre avec candidat fichier complet f3d76b118907af80e427699ca6731ec20fc03023.

## Tests réels du nouveau point d'entrée
Local conteneur Python 3.13.5 : scénario all 3/3 exit0 ; chacun des trois scénarios sélectionné seul 1/1 exit0 ; mutation de restore_subset.py refusée exit1 avant ROUNDTRIP ; scénario real refusé exit2 ; mode -O refusé exit2. Les scénarios répétés servent à vérifier le nouveau point d'entrée, pas à cumuler les compteurs F24. Archive OWNER 23796 octets SHA256 7c8d3a26e6c2f0437132badc006e80570952e44cd6b0cb690c39862257ff8fe8 ; archive ZIP CRC sans erreur, extraite en répertoire neuf et exécutée exit0 3/3. Journal brut de cette exécution F24_OWNER_PILOT_LOCAL_20261213.log blob a3924251de4e2b73e3294ec7020b1b25af99929f.
- Observations de refus : MUTATED_BUNDLE_EXIT 1 PILOT_REFUSED: empreinte non conforme: m06_f24_pilot_assets/restore_subset.py ; UNKNOWN_SCENARIO_EXIT 2 ; OPTIMIZED_MODE_EXIT 2 PILOT_REFUSED: Python 3.11+ POSIX sans optimisation requis.
- Limites : code natif extrait et adaptateurs maintenance/permissions explicites ; aucun runtime Hermes complet, aucune vraie autorité STOP/DB, aucun chiffrement de ce pilote, aucune persistance, aucune restauration réelle. Pas une revue indépendante. Pas de nouveau coût engagé.

## Développement restant, sans retarder ce pilote
SQLite local (native copy exact extrait SHA256 29c3b9b79d4b1c819594c131bab36efcfec51506003b282da3f0ec2d16d32461) 10/10 sur fixtures, [journal](F24_SQLITE_LOCAL_20261213.log) et [témoin](F24_SQLITE_LOCAL_WITNESS.py). Générations natives incohérentes 2,3,3 malgré intégrité par DB, garde prépublication refuse. Le témoin local réutilise copie native pour récupération neuve, pas _safe_restore_db complet. Candidat Oracle tools/m06_f24_sqlite_dev.py f13f2a2b4e7c05205835568ec0c856a6bd99b3eb : PID825825 pins vérifiés, RuntimeMaxSec60s atteint avant verdict, exit1, unité collectée, Quant service PID786136 active et timestamp inchangés avant/après. [RED](F24_ORACLE_SQLITE_RED_20261213.log). Relance instrumentée avec tmpfs explicitement vérifié refusée par garde de concurrence PID826024, exit75, aucun test ; à la dernière observation PID826155 M02 actif. Aucun contournement. Next : lancer en fenêtre réellement libre avec tmpfs vérifié et trace, puis connecter cohérence métier/autorité réelle.
Chiffrement GnuPG local 13/13, [journal](F24_ENCRYPTED_LOCAL_20261213.log), tools/m06_f24_encrypted_dev.py 4b9bd44cb5cb9ea4a5d20a313e3411355ae76310. GPG 2.4.7 local, agent dédié nettoyé, clé éphémère, mauvaise clé/corruption/refus de chemin/écrasement. GPG présent sur Oracle, restic et age non observés dans PATH ; aucune installation. Candidat expérimental, pas intégration F24 chiffrée, sélection de production ni qualification Oracle. Next : relier enveloppe et capture/restauration dans le même témoin, puis Oracle sans concurrence et preuve de politique clé.
F24 global non qualifié ; L10 PARK/UNKNOWN, R8 non exécuté, endurance 0/3 et N4/N5 UNKNOWN. INT01–INT07 intacts. Pilote local utilisable maintenant dans son scope, expérimental distinct, aucun accès réel.
