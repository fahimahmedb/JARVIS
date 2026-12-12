# Etat canonique JARVIS
Date : 2026-12-12. Coordinateur : rôle attribué pour la session. Aucun service JARVIS H24 confirmé. Oracle cible unique.
## Situation
L00 : LIVRE — dépôt GitHub privé créé et HEAD vérifié ; gouvernance portable, 9 rôles, 10 skills, 13 lots et preuves archivées. Reçu evidence/lot-00/RECEIPT.md. Contrôle documentaire PASS, protection serveur BLOCK (HTTP 403).
L01 : LIVRE_TECHNIQUE_LOCAL — 26/26 tests, recette CLI 4 reçus uniques, STOP, PARK, restauration et idle ; evidence/lot-01/DELIVERY.md. Revue indépendante et recette OWNER UNKNOWN.
L02 : LIVRE_TECHNIQUE_LOCAL — ordonnanceur borné, 6 nouveaux tests processus réels, 32/32 cumulés ; evidence/lot-02/DELIVERY.md. Pas de service permanent activé.
L03 : PARTIEL — L03A adaptateur loopback et contrat qualifiés, 10 tests nouveaux, 42 cumulés ; evidence/lot-03/DELIVERY.md. L03B M01 EN_RECETTE_ORACLE — service GPT-OSS HTTP loopback vérifié par sortie OWNER ; inférence et benchmark utiles non confirmés. Mac NO-GO (b11742/b6500, evidence/lot-03b/DELIVERY.md).
L04 : PARTIEL — L04A lecture canonique Git synthétique qualifiée, 11 tests nouveaux, 53 cumulés ; evidence/lot-04/DELIVERY.md. Projets réels L04B non admis.
L05 : PARTIEL — L05A parcours autonome synthétique Git->admission->scheduler->preuve, 15 tests nouveaux, 68 cumulés ; evidence/lot-05/DELIVERY.md. L05B intelligence réelle BLOCK L03B.
L06 : PARTIEL — L06A cinq outils locaux typés, 5/5 tests ciblés ; evidence/lot-06/DELIVERY.md. L06B outils généraux et réels BLOCK L11.
L07 : PARTIEL — L07A workers scoped et concurrence réelle, 5 nouveaux tests, 78 cumulés ; evidence/lot-07/DELIVERY.md. L07B agents IA et isolation OS non qualifiés.
L08 : PARK — vrais projets hors pilote ; permissions et L11 requis.
L09 : PARTIEL — L09A dashboard local read-only, 2/2 tests ciblés ; evidence/lot-09/DELIVERY.md. L09B iPhone/authentification/commandes BLOCK.
L10 : PARK — apprentissage sans corpus réel ni modèle qualifié, éviter métrique artificielle.
L11 : PARTIEL — L11A délai mur modèle et canari OS Mac qualifiés ; 81/81 tests cumulés + canari séparé ; evidence/lot-11/DELIVERY.md. L11B droits, sandbox production/Linux, auth, facturation et egress réels BLOCK/UNKNOWN.
L12 : EN_RECETTE_ORACLE — release dc8309a14c21968cbd645cd1a080ffbfe6e7a050 transférée ; M01 partiel (evidence/oracle/M01_PARTIAL.md). Pas de service permanent ni endurance.
## Preuves
- Cadrage/besoins/SFD : d9f432a35acb54ef6dc41c6ef9877d2779d17391.
- Développement : 1552fdb1423beb73ae9fe78279dafcb447905b37.
- Stratégie : e401764203060210fd32216e31e9cfd97094bba5.
- Qualification et correction : bfa0ec11c30589c3b0d2fbc61cbe2523379f13e7 ; evidence/lot-01/ contient les logs RED/GREEN et leur reçu.
## Blocages et inconnues
Oracle instance RUNNING 2 OCPU/12 Go ; SSH OWNER et sudo confirmés ; service IA actif et endpoint modèle répond selon stdout OWNER. Hash, inférence, recette ARM, état final du timer Quant V2 et facturation UNKNOWN. SSH via outil précédemment bloqué. Bandeau 4/24 contradictoire avec Free Tier officiel 2/12 ; aucun resize. Aucun contournement. Deuxième recherche en attente ; intégrer si elle change une décision, sans refaire les lots. Quotas et confidentialité des API gratuites non qualifiés. Revue indépendante UNKNOWN. Rulesets GitHub privés : BLOCK observé (HTTP 403, GitHub Pro ou dépôt public requis). Ne pas contourner ni acheter ; confidentialité conservée. Séparation technique des agents et protections serveur non garanties.
## Prochaine action
Oracle-first, ADR-0003 et chemin critique M01–M06. M01 transféré et API modèle confirmée ; PID SSH 77982 n'est plus présent (contrôle Mac PID 78782), verdict distant UNKNOWN. Ne pas rejouer M01. Lire le reçu existant via tools/verify_oracle_m01.py ; deploy/oracle_m02_stage.sh ne lance le benchmark gelé que si preuve M01 complète et PID modèle inchangé. Si échec, corriger la première cause observée. M02 préparé (docs/oracle/m02, corpus, runner) ; M03 préparé (docs/oracle/m03, oracle_wake, unités systemd), non installé ni activé. Mac administration/transfert seulement. L09B.1 reste PARK sur sa branche.

## Condition de réouverture
Contradiction primaire, changement de code/contrat, incident ou nouvelle recherche changeant une décision. Pas de réaudit gratuit.
