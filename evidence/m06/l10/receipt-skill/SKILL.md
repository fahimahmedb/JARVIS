---
name: m06-receipt-verification
description: Vérifier une citation de reçu sur un blob Git actuel, avec son périmètre et son contexte.
---

# Vérification de reçus versionnés — candidat DEV

Utiliser le lecteur M04 GitMemory et le garde de citation Hermes existants ; le raccord expérimental est tools/m06_l10_receipt_dev.py.

1. Partir d'une autorisation courante émise par le contrôleur, liée au projet, au commit, au chemin et au blob. Ne pas s'auto-attribuer une autorisation.
2. Lire uniquement le document autorisé au HEAD attendu, puis vérifier les octets et la citation exacte.
3. Retourner l'identité Git, la ligne et son contexte. Distinguer une citation exacte d'un fait corroboré ; une citation seule laisse claim_status UNKNOWN.
4. Refuser les versions obsolètes, les chemins non admis, les citations ambiguës et les incohérences d'identité. Ne pas remplacer une preuve manquante par un résumé.
5. Conserver les résultats négatifs et limites dans les reçus existants. Ne pas modifier le mandat, les autorisations, les critères, les skills actifs ou la mémoire canonique automatiquement.

Périmètre démontré : fixtures Git synthétiques, sans modèle. Candidat non activé ; aucune revendication senior/expert ni gain intellectuel établi. Les citations, même exactes, ne donnent aucun droit de reprise ou d'action.
