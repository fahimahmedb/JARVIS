# Réconciliation — preuve transverse de course sur parent et limites du candidat M01

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_TRANSVERSE_EVIDENCE_CONSUMPTION` / `UNKNOWN_ANCESTOR_CHAIN_PROTECTION` / `PARK_PATCH_PENDING_RECONCILIATION`

## Preuve transverse consommée, sans rejeu

Le sujet commun est PR #105, toujours OPEN/DRAFT, HEAD `314c0503f2227571432f6c7f342ab8c9efc0fd82` au contrôle. Son auteur n'a pas modifié la branche source depuis `2026-12-16T01:29:21Z`.

Deux preuves Transverse distinctes existent déjà :
- `support/transverse-m01-repair-log-parent-permissions-20261216`, HEAD `815c884bad5a0edf42e0e102efb19e31ed2b557d`, reçu blob `6900b14705de501c1d2f748b061c62b8259c1be2`, reproducer blob `55dea2c8a8259261b3b3812125d9d395e1aaf948`, terminal blob `3813d0b60d874ceec120bccfee17bc07d8657e42`.
- `support/transverse-m01-repair-parent-race-20261216`, HEAD `273d06a64a05a16686120c375426bd9a19cf03fb`, pins le même source exact et le terminal de la contre-épreuve.

La preuve Transverse rapporte, dans une fixture Linux isolée, qu'un parent partagé non sticky en mode inscriptible a permis à un UID étranger de remplacer l'entrée du répertoire de run malgré son mode enfant `0700`, puis que `tee` a écrit hors de la destination attendue. Les contrôles sticky et non-inscriptible ont réussi. Ce scénario n'a pas été rejoué ici.

## Challenge du candidat de cette branche

Le candidat corrigé `deploy/oracle_m01_repair.sh` blob `f95a4783dd48c86af37b458e2d308668d6f2efd7` refuse directement une base dont le mode présente les bits groupe/autres `022`, et les tests locaux refusent `0770` et `0777`. Cela traite le prérequis direct testé par Transverse si le répertoire concerné est exactement l'un des trois répertoires vérifiés au moment du contrôle.

Limite importante : `require_private_dir` vérifie le répertoire cible, pas toute sa chaîne d'ancêtres. Un ancêtre inscriptible non sticky pourrait permettre de remplacer le répertoire cible même si ce dernier est possédé par l'UID courant et non inscriptible par groupe/autres. Aucun contrôle de la chaîne d'ancêtres, aucune course et aucun mode hôte réel ne sont qualifiés dans cette branche. Le garde rejette aussi `1777` par conservatisme ; il ne modélise pas explicitement la protection sticky.

## Décision

- Ce candidat n'est pas présenté comme correction complète de la course transverse.
- Ne pas créer de deuxième PR ni modifier PR #105 pendant que son titulaire/consommateur n'a pas réconcilié les preuves.
- Ne pas rejouer le test de remplacement cross-UID déjà exécuté par Transverse.
- `PARK_PATCH_PENDING_ANCESTOR_CHAIN_RECONCILIATION` : M01 doit examiner les chemins réels déjà admis et choisir une correction minimale couvrant les ancêtres remplaçables, ou documenter une protection effective par preuve primaire.
- Revue distincte si requise par le processus, puis admission OWNER avant tout lancement du script de réparation.

Aucun code supplémentaire, PR, commentaire, merge, rebase, ETAT.md, service, timer, hôte, permission, token, secret, STOP, coût ou activation modifié. Aucun script de réparation ou effet Quant exécuté.
