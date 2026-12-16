# Reçu M01 — Garde du graphe systemd Install/Also

- Lot : M01-SYSTEMD-INSTALL-ALSO-DROPIN-GRAPH-20261216
- Date : 2026-12-16
- Statut : PASS scoped — correctif de test proposé, aucune intégration ni activation.
- Périmètre : qualification défensive et synthétique du chemin d'installation systemd du service Oracle.

## Base vérifiée

- Branche parente : m01/systemd-install-also-policy-guard-20261216
- Commit parent exact : e9b7e3687750458b90493cc4f4e5e5511c479fac
- PR #108 : ouverte, brouillon, non fusionnée ; base m01/systemd-requisite-guard-20261216.
- Unité candidate : deploy/systemd/jarvis-oracle.service, blob b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187.
- Ancien matcher : evidence/oracle/m01/systemd-requisite-guard-20261216/test_systemd_install_also_guard.sh, blob a375185d49503ac93eb1f9cdc51ae1f515b98375.

## Constat et contre-épreuves

Le matcher précédent inspectait le fichier principal, pas le graphe effectif d'installation. Les essais systemctl --root ont confirmé des activations indirectes de quant-local-model.service par :

1. Un [Install] Also fourni dans les drop-ins sous /etc, /run, /usr/local/lib et /usr/lib.
2. Un drop-in .conf symboliquement lié.
3. Une chaîne d'alias symboliques, y compris cible absolue interprétée dans --root.
4. Une chaîne transitive Also entre unités.
5. L'expansion de %i dans une unité template référencée.

Les contrôles négatifs ont confirmé qu'une unité telemetry sans lien vers Quant n'est pas signalée et qu'un cycle non relié à Quant termine sans faux positif.

## Correction proposée

Le script de recette appelle désormais systemd_install_also_graph_guard.py. Le contrôle parcourt les chemins d'unités renvoyés par systemd-analyze unit-paths, les drop-ins, les liens symboliques, les alias et la fermeture transitive des directives Install/Also. Il résout les instances template et les spécificateurs %n, %i, %p et %j. Tout spécificateur dynamique non reconnu est bloqué par prudence. Les cycles sont bornés par un ensemble de chemins déjà visités.

Le mode --dropin-only exécute uniquement les nouvelles contre-épreuves, sans rejouer les contrôles historiques déjà consignés. Le mode complet conserve les tests précédents et ajoute cette qualification.

## Tests réellement exécutés

- bash -n sur le script de recette : PASS.
- python3 -m py_compile sur le garde Python : PASS.
- bash test_systemd_install_also_guard.sh --dropin-only deploy/systemd/jarvis-oracle.service : PASS, 11/11 cas.
- systemctl --root=... enable exécuté uniquement sur des racines temporaires ; liens symboliques observés dans ces racines.
- Aucun démarrage/arrêt de service, aucun gestionnaire systemd réel sollicité, aucune modification de l'hôte.

## Identités des artefacts

- Script Bash : blob 8217d5370706f0713f8efa8a6c4b80b439d79d94 ; SHA-256 231d8f63c518620b4dd3ead3f790e49c1b9428309e2f124ad9a5151c1ba593d7 ; 6 378 octets.
- Garde Python : blob 721027fdc9f81e75dcc0ea79833cd758163cc41b ; SHA-256 82b4828669ca1f9a15459cc6fd9e3b7e77af1d3c1326245e2b644b8032080edf ; 15 191 octets.
- Journal de test : blob 614c55ea65b97770d3dac5e2a4cf5069ffda043d ; SHA-256 c1f264cbf63902edccfce803cba38303147de0a1b1a1a1a4a5bd1c5e263a9e67 ; 912 octets.

## Limites et décision

- Environnement de qualification : systemd 257.9 ; aucune preuve sur la configuration installée d'un hôte réel.
- Les chemins systemd de générateurs figurent dans l'inventaire dynamique du garde ; les essais sémantiques systemctl ont porté sur les quatre chemins standard persistants/runtime listés dans le journal.
- Le contrôle est conservateur : un spécificateur inconnu bloque ; les affectations remplacées ou réinitialisées dans des drop-ins peuvent donc produire un blocage prudent.
- Ce PASS ne vaut ni admission, ni promotion, ni intégration, ni activation, ni preuve end-to-end.
- Aucun droit, jeton, secret, service Quant, projet réel ou paramètre de protection GitHub n'a été modifié.
- Suite : proposer le correctif à la branche PR #108 via une PR fille en brouillon. Garder PR #101 et PR #108 en PARK pour revue/consommation ; ne rien fusionner ni activer.
