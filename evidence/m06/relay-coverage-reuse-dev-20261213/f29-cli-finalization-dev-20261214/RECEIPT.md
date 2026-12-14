# M06 — F29 finalisation CLI native — DEV local, 2026-12-14

PASS_SCOPE_M06_F29_CLI_FINALIZATION_WITNESS_DEV_ONLY. Lot distinct du renderer et contrôle de corps du commit 9a340422f25347a7c9d0a26aa0c150b50064d8a6. Objectif : savoir si une preuve de préchargement suffit pour attribuer un gain à F29, sans modèle ni activation.

## Entrées et provenance
- Hermes stock 750c82d8c6ea29fe0d431cd71d4baef86692eb64, cli.py 5eed759b691dfcef8ecdc9215092c11dac1cfe14 (85176 B, Git SHA1 recomputé sur fichier complet). Méthode finalize_preloaded_skills lignes 989–1024 incluses + LF, cli_finalize.py 1956 B, blob local 6632878ca456f717e76f86ebf58881c3703c8807. Source native inchangée, compilée avec seul préfixe de classe.
- cli.py L1619–1630 : thread de chargement auto puis explicite ; L989–1023 : join(timeout=120), marque finalisé, consomme les résultats existants, sans vérifier is_alive après join. L1022 : bloc explicite ajouté au système. Route CLI seulement ; pas une affirmation de la route utilisée par une future mission.
- Archive gzip JSON (script + 2 journaux), blob c99ee263ad03a2465d591a446dede9af616f642e, gzip 2282 B SHA256 04f3f215ff6ffa17e12cbd9354cc8b072b4550496b30c5252e39a541094d7d27. cli_probe.py f09e69885a8e808ec2becb559f4c2632368f39a8 ; cli_probe.log 6ad33f6686c8197a50310bac6de3f9f3a7248115 ; cli_probe_confirm.log 4cdcc6ff0c2523464fabf6a8da4c6d647ab5a03b.
- Python 3.13.5 isolé -I -B, PID610, journal 5/5 et exit Python 0 mais outil englobant status 1 contradictoire : confirmation unique PID623, 5/5 et PYTHON_EXIT=0 / outil succès. Compter 5 méthodes distinctes, pas 10. Audit Python : aucune tentative process/réseau ; pas une sandbox OS attestée.

## Résultats réels du probe
1. Préchargement terminé : ajout du bloc une fois et idempotence.
2. Vrai thread local bloqué sur Event, adaptateur join qui réduit le délai demandé de 120 s à zéro : état finalisé pendant que thread vivant, système reste baseline. Après libération du thread et résultat disponible, nouvel appel ignore le résultat tardif. Témoin déterministe d'un état atteignable à l'expiration du join ; aucune attente réelle 120 s, aucun incident observé en production.
3. Auto-load nom présent et résultat explicite sans bloc : bookkeeping de nom positif mais système CLI explicite inchangé. Auto-load pourrait être injecté séparément plus loin : ne pas généraliser à la requête finale.
4. Tous les noms manquants : ValueError explicite.
5. Manque partiel : continuation avec une autre compétence, cible absente ; pas de preuve du traitement attendu.
Bloc synthétique et adaptateurs de jointure/format de noms ; aucun candidat chargé dans runtime Hermes, aucun modèle, provider, outil réel ou appel externe. Ne pas compter comme qualification native complète.

## Décision de raccord
REUSE : lors d'un futur essai B/B+F29 sur route admise, absence du bloc exact attendu, préchargement partiel ou tardif : ne pas attribuer le résultat au candidat. Comparer le premier corps effectif et le traitement gelé (paquet, racine, rendu, identité de définition, budget) comme déjà prévu ; confirmer chaque route choisie, y compris auto-load séparé le cas échéant. Pas de nouveau gate global ni patch stock tant que cette route n'est pas choisie et qu'un incident réel n'est pas établi. F29 gain UNKNOWN ; R8 NON_EXECUTED ; production, activation, main, ETAT, droits et coûts inchangés.

Reproduction : extraire cli.py au pin indiqué, lignes 989–1024 + LF (1956 octets), vérifier le Git blob ; décoder archive gzip JSON vers fichiers dans scratch privé mode 700 ; exécuter `python3 -I -B cli_probe.py` dans environnement minimal. Ne pas rejouer sans changement de sujet ou besoin matériel.
