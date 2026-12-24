# SFD plateforme M01 — complément public prospectif

Cette spécification décrit un candidat isolé, sans migration, déploiement, service actif ni garantie de disponibilité. Les spécifications et preuves privées ne sont pas publiées.

## Admission et fonctionnement
| ID | Règle cible | Critère d'acceptation |
|---|---|---|
| P01 | Un registre natif détient la décision; le transport ne possède aucune file distincte. | Un même identifiant stable ne peut produire deux appels après UNKNOWN. |
| P02 | Catalogue, prix total et identité exacts avant émission. | Alias inconnu, taille/quotas ou tarif non prouvés -> refus. |
| P03 | Coût attendu nul != montant effectivement facturé. | État financier inconnu conservé; écart ou activité concurrente -> quarantaine. |
| P04 | Autorisation précise données/route et secret remis localement. | Aucun secret dans argument, logs, fixture ou source; pas de fallback. |
| P05 | Lease, arrêt et reprise bornés par l'autorité native. | Deadline arrête le travail local; effet distant incertain reste UNKNOWN. |
| P06 | Intégrité du paquet et staging dans un répertoire privé neuf. | Pins indépendants, collisions, traversées, liens et données non manifestées refusés. |
| P07 | État opérationnel observé séparé d'une promesse de service. | Provenance, fraîcheur et statut économique obligatoires; aucun probe payant. |
| P08 | Version en usage conservée jusqu'au lot de recette approuvé. | Aucun remplacement service, mémoire, droits, clé ou migration induite par staging. |

## Voix — contrat prospectif
Le produit garde une entrée texte. Les interfaces locales audio font l'objet d'une recette distincte; le prototype de ce dossier ne manipule que des métadonnées et digests.
- V01 : microphone déclenché volontairement, uniquement permission valide et app visible; indicateur visible. Refus ou ressource non établie => texte.
- V02 : capture bornée; audio volatil chez l'interface locale. Aucun octet audio dans les reçus, fichiers ou réseau de ce contrat.
- V03 : STT/TTS locaux à qualifier selon matériel/langue; pas de fournisseur implicite, d'activation payante ou d'audio synthétisé par le prototype.
- V04 : brouillon transcrit éditable; consentement explicite au digest exact avant handoff; classification publique/synthétique seule possible pour une voie extérieure admise séparément.
- V05 : une proposition de tour au registre natif; la reconnaissance vocale n'est ni autorité ni validation de l'effet externe.
- V06 : résultat vérifié lié au tour et droits actuels; playback prêt seulement si qualifié, puis geste ou préférence de session explicite, sinon texte.
- V07 : interruption locale, ne jamais annuler par fermeture/révocation; demande de STOP ciblé distincte et qualifiée, avec geste; UNKNOWN n'est pas succès ni autorisation de rejouer.
- V08 : capture/lecture arrêtée à révocation ou fermeture; tour natif admis détaché continue, reçu tardif ne réactive pas la session. Nouvelle session = nouvelle preuve politique.
- V09 : animation dérivée de l'état réel; réduction du mouvement statique.
- V10 : pas d'écoute de fond ni activation automatique, mémoire durable conservée par le registre natif, hors audio.

## Recette
Lancer uniquement les fixtures Python sans réseau inscrites dans le journal. Autorité native, OS réel, staging immuable, qualification locale audio, permissions et cycle d'endurance restent des preuves distinctes. Les limites des fixtures ne doivent jamais être promues en SLA.
