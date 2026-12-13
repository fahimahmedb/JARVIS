# M06 — delta F24 publication chiffrée, DEV local

Date : 2026-12-13. Parent relais : 47c6eb5e9e3c85e226164cc7bce4074dd50069e3. Main observé avant publication : f58ab30710f217b11912e5251eb3dccac63ac885 (lot M01, pas de chemin M06 dans ce commit).

## Exécution

PASS_SCOPE_F24_ENCRYPTED_PUBLICATION_DELTA_DEV=4/4. Python 3.13.5, Linux x86_64, PID contrôleur 1398, GnuPG 2.4.7. Code retour Python imprimé par le shell : 0 ; statut externe du wrapper de commande : 1 (discordance conservée, pas de replay). Relecture du journal et absence du scratch contrôlées par commande séparée. Six sous-processus : 0/0/73/73/0/2 attendus, tous observés. Nettoyage de chaque agent GPG : 0. 7,840 s cumulées des sous-processus (hors orchestration), aucun benchmark comparatif.

Pins vérifiés avant exécution :
- candidat publication retenue : 2ea86d9b54ae587de25fb22632261933e03532f9 (patch du lot précédent, original 0294dc4210aefe2e68ab22080bae84903feabc9d) ;
- chiffrement/déchiffrement : 4b9bd44cb5cb9ea4a5d20a313e3411355ae76310 ;
- durable_write : module 468ea91399da5bc6c0afb168de8c89eb278c86c1.

Le test appelle create/recover du candidat, seal/open_bundle de l'enveloppe GnuPG exacte, durable_write exact. Adaptateur explicite de production et de restitution de trois fichiers synthétiques, aucune capture/restauration native Hermes exécutée dans ce delta. La reconstruction locale complète des dépendances natives a été interrompue au profit du test de la frontière modifiée (transfert coûteux du connecteur) ; pilote owner récupéré au blob c8b65f2fc05e4f26b9e3bf05831db6e640db5cf2 mais non exécuté.

| Cas | Observation |
|---|---|
| Nominal, nouveau processus de récupération | 3 fichiers exacts, archive de 10315 octets, 0/0 |
| Interruption après première écriture durable, avant rename | 73 ; pas de nouveau dossier final, lecture publique du staging refusée |
| Interruption immédiatement après rename, avant ACK | 73 ; dossier final complet, nouveau processus récupère les trois fichiers exacts avec reçu prépublication obtenu par le banc |
| Mauvaise clé après publication sans ACK | 2 ; aucun fichier restauré, aucune confirmation de récupération |

Archive antérieure, inode et mode du parent préservés. Fixtures supprimées. Clés aléatoires éphémères transmises par pipe, pas de clé dans les preuves.

## Preuves

- encrypted-publication-delta.tar.xz : blob 944669d229cead747176aa9b63a9026d42599e2a, 3708 octets, SHA256 16fefff58f6941ddcc2ae0b9500e347bad4fb71669326292ad28cd736df3b04f.
- encrypted_publication_delta.py : blob 5f8af8794aef8e2827b1f16b4596ff61385d6dc6.
- encrypted_publication_delta.log : blob 7d7fc1cddec4fe40651afe2bffc798dce537ebb2.

Reproduction : extraire le banc et le journal ; récupérer les trois modules aux pins ci-dessus (candidat construit en appliquant retained_candidate.patch de publish-delta.tar.xz sur l'original exact), placer les modules à côté du banc puis lancer python -I -B encrypted_publication_delta.py. GPG 2.4.7 local existant, Linux avec renameat2.

## Décision et limite

Conserver la correction comme candidat DEV, pas de promotion ni activation. Les preuves précédentes F24 restent acquises ; le nouveau delta ne démontre ni coupure électrique, ni persistance après perte machine, ni sécurité vis-à-vis du même UID, ni RPO/RTO, ni autorité native. La récupération sans ACK suppose un reçu indépendant disponible ; le banc l'obtient avant publication mais ce mécanisme n'est pas prouvé en exploitation réelle. Ne pas supprimer automatiquement les staging après arrêt brutal, ni rejouer l'opération sans réconciliation. Aucun accès ARM/AMD/Mac, aucun secret réel, coût additionnel engagé 0 EUR.

Prochain geste : intégration isolée du patch à la chaîne native déjà prouvée, une seule recette delta avec les dépendances épinglées ; ensuite qualification F24 dans un environnement autorisé et réconcilié avec M03/M05, stockage indépendant et conservation sûre des clés/reçus. R8 modèle réel reste soumis à qualification M02 et autorisation d'exécution effective M06. Ne pas écrire main/ETAT ni utiliser les droits M03 ; garder le relais isolé tant que l'ancien fil n'est pas réconcilié.
