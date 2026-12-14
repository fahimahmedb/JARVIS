# M05 — appui indépendant, contrôle de budget tmpfs et terminal

14/12/2026. Lot annoncé #21 7683239042. Base M05 5fd20bf9091a7b53fd3ebc7bf4da0b21d569e951, enveloppe historique blob 76c82768a3d9d2812d6ff3d7400506e0c96968fc relue intégralement, M01 7683044549 consommé. Aucun lancement hôte, pas de stage, build ou changement de droits. Le contrôle `dd` refusé n'a pas été rejoué ni remplacé.

## Delta réutilisable
`m05_tmpfs_budget_dev.py` commit e8a415933130996b9c712120e4c9776f69b8d00a, Git blob 7381b56da44f810b640db30b604bb41fdb262cf0, SHA256 2f780b05de9afe8ee12b4c94e8432a01e014b02a68f571090b83f9c20ca7bac5. Source calculée localement et relue intégralement à ce commit. Un prédicat pur, sans accès hôte, sans nouvelle infrastructure. Valeurs proposées par M01 : FS racine >= 24 156 209 421 B, MemAvailable >= 4 500 000 KiB, occupation totale du tmpfs <= 1 879 048 192 B (1,75 Gio), budget cgroup historique 3 Gio deps/4 Gio build/test. Admission prévisionnelle : réserve RAM + limite entière enfant + croissance restante jusqu'au cap global tmpfs. Les pages existantes sont prises en compte via MemAvailable frais ; la croissance future est comptée de façon conservatrice même si elle est également chargée au cgroup. Pas de réservation ni de quota atomique. Si la source de mesure n'est pas fraîche, si l'identité des deux FS n'est pas vérifiée, si les compteurs sont incohérents ou si une concurrence est inconnue, refuser. Le plafond tmpfs global est volontairement plus strict que le plafond de la seule arborescence scratch.

Challenge concret du wrapper historique : la boucle n'échantillonne les seuils que pendant ActiveState active/activating ; la fin du processus peut intervenir entre deux échantillons. Le code de sortie enfant peut être zéro alors que l'état de fin n'a pas permis le nettoyage de l'enveloppe. Ajouter un échantillon terminal frais et conditionner le PASS à l'absence de motif STOP, au code enfant exact, au marqueur de phase vérifié, à la quiescence et au nettoyage de l'enveloppe propres. Le scratch nécessaire à la prochaine phase n'est pas supprimé à ce moment. Ni le marqueur ni les booléens ne font preuve par eux-mêmes : ils doivent être produits par le contrôleur fiable, jamais par un client, un modèle ou une déclaration du worker.

Raccord proposé à M05 : copier les prédicats dans le wrapper contrôleur piné, pas importer un module arbitraire depuis le scratch UID994. Collecter root_free avec statvfs f_bavail * f_frsize sur / ; occupation globale tmpfs avec (f_blocks-f_bfree)*f_frsize et disponibilité f_bavail * f_frsize sur le montage attendu, sans se fier à du ou à la taille apparente du dossier. Vérifier type et identité du montage, séparation FS racine, UID/GID/enveloppe, absence de conflit sous gardes déjà applicables. Appeler preflight avant chaque phase enfant, current_reasons durant la supervision, terminal_reasons après arrêt/quiescence/cleanup de l'unité avec échantillon frais. Si résultat non vide, pas de PASS ni de scellement. Conserver tous les contrôles historiques, les limites cgroup, ingress, réseau, temps, permissions et la preuve du delta. Le staging root et l'extraction doivent rester bornés séparément ; ce prédicat ne les autorise pas. Si plafond seulement sondé et pas suffisamment applicable, BLOCK. Contrôler OOM/memory.events et données réellement allouées avant toute copie du nouveau renderer ; réserve C2 et ancien renderer préservés. Aucun système d'autorité remplacé. Aucun appel de build dans ce lot.

## Terminal primaire
Deux exécutions locales de la source exacte dans le conteneur Chat isolé : PID440 (11 tests unittest OK, pipeline tee sans code Python explicite), puis PID473 avec capture explicite du code Python. Extrait intégral de la seconde :
```
PID 473
test_bad_counter_and_mount_observations (__main__.Tests.test_bad_counter_and_mount_observations) ... ok
test_existing_tmpfs_allocation (__main__.Tests.test_existing_tmpfs_allocation) ... ok
test_insufficient_tmpfs_capacity (__main__.Tests.test_insufficient_tmpfs_capacity) ... ok
test_memory_floor_exact_and_below (__main__.Tests.test_memory_floor_exact_and_below) ... ok
test_nominal_historical_snapshot (__main__.Tests.test_nominal_historical_snapshot) ... ok
test_phase_limits_differ (__main__.Tests.test_phase_limits_differ) ... ok
test_preflight_memory_threshold (__main__.Tests.test_preflight_memory_threshold) ... ok
test_root_floor_exact_and_below (__main__.Tests.test_root_floor_exact_and_below) ... ok
test_terminal_detects_resource_failure_after_success (__main__.Tests.test_terminal_detects_resource_failure_after_success) ... ok
test_terminal_fail_closed_on_lifecycle (__main__.Tests.test_terminal_fail_closed_on_lifecycle) ... ok
test_tmpfs_cap_global (__main__.Tests.test_tmpfs_cap_global) ... ok

----------------------------------------------------------------------
Ran 11 tests in 0.001s

OK
PYTHON_EXIT=0
Python 3.13.5
7381b56da44f810b640db30b604bb41fdb262cf0
2f780b05de9afe8ee12b4c94e8432a01e014b02a68f571090b83f9c20ca7bac5  /tmp/m05-budget-support.UPcezx9G/m05_tmpfs_budget_dev.py
PASS_OWN_SCRATCH_CLEANED
```
Le statut externe container.exec a toutefois été rapporté 1 malgré le code Python 0 et les marqueurs ci-dessus : conserver la contradiction, ne pas annoncer un PASS du wrapper externe. Vérification indépendante ultérieure réellement exécutée : INDEPENDENT_SCRATCH_ABSENT, PID473_PRESENT=no. Aucun scratch ou processus de ce lot restant constaté.

Décision : PASS_SCOPE_PURE_BUDGET_PREDICATES_TESTS_ONLY (11/11 assertions de test au sens unittest, avec sous-cas), wrapper externe contradictoire. Aucun nouveau relevé Oracle, aucune preuve d'exécution UID994 dans tmpfs, d'autorité, de limite atomique, de build, DOM ou iPhone. M05 peut intégrer ces fonctions si elles réduisent son delta ; sinon REUSE de sa propre enveloppe équivalente, pas de nouveau test identique. Ce lot est libéré. Aucun coût, droit, lancement Oracle/Mac/AMD, activation, merge ou modification main/ETAT.
