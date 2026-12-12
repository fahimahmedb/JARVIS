# COORDINATEUR — compte Hermes créé et passation L09A — 2026-12-12

Base main f4f90d032c0f48f1f3467aca2f7754597f8e4bf8, ETAT 89e5940aaeda2545f84c2cf1194680598b177920, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df ; rôle coordinateur 977a967820a1a934edeb212453a0373a813e32fa. Reçu de stage f990b86b8b293776cdf60dd1ff293a46eb303cfb, blob 8c97d36b14e0c5e271e397efdee92087abecb0f8. Autorisation OWNER 20h43 limitée à compte/dossier/sources existantes, confirmée par panneau pour la commande exacte. Aucun élargissement.

## Lot 1 — résultat de la commande autorisée, sans rejeu
Appel get_tool_result call_id 3758dc77-a2e9-4a00-8768-240496c1902b, appareil 8ceea4d9-4c05-4e47-8030-07f293642676. Résultat primaire :
```text
Process started with PID 788991 (shell: /bin/bash)
active
active
EXISTING_SUDO_PERMISSION_USERADD_CONFIRMED
jarvis-qual:x:994:987::/var/lib/jarvis-qual:/usr/sbin/nologin
uid=994(jarvis-qual) gid=987(jarvis-qual) groups=987(jarvis-qual)
ACCOUNT_CREATED
700 jarvis-qual jarvis-qual /var/lib/jarvis-qual
PASS_DEDICATED_ACCOUNT_AND_SOURCE_PREPARED
ACCOUNT_PREP_EXIT=0
Process 788991 has finished execution
```
PASS_DEDICATED_ACCOUNT_AND_SOURCE_PREPARED ; BLOCK_TECHNICAL_CONFIRMATION_ACCOUNT_PREP levé. Le clone n'a pas été refait. Aucun sudoers ou groupe privilégié ajouté. Aucune installation, téléchargement ou mise en service.

## Lot 2 — vérification externe post-création
PID 789092 terminé, lecture seule. Sortie :
```text
2026-12-12T19:50:30Z
jarvis-qual:x:994:987::/var/lib/jarvis-qual:/usr/sbin/nologin
uid=994(jarvis-qual) gid=987(jarvis-qual) groups=987(jarvis-qual)
directory 700 jarvis-qual jarvis-qual /var/lib/jarvis-qual
STAGE_MOVED
UBUNTU_UNPRIVILEGED_READ_DENIED
MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
PASS_POST_CREATE_EXTERNAL_CHECK
```
PASS_SCOPE_EXTERNAL_POST_CREATE. États Quant identiques aux instantanés de départ, pas une preuve de continuité absolue. Contre-exemple : mode 0700 et source déplacée n'établissent ni contenu exact accessible au compte, ni verrou mot de passe, ni egress. Le contrôle intérieur reste nécessaire.

## Lot 3 — vérification sous identité dédiée soumise, non exécutée au retour
Commande de lecture seule : sudo -n passwd -S jarvis-qual (statut L exigé, pas de hash secret), sudo -n -u jarvis-qual env -i HOME=/var/lib/jarvis-qual PATH=/usr/bin:/bin GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_OPTIONAL_LOCKS=0 ; tests UID 994/GID 987/groupe unique, refus traversée /home/ubuntu et lecture du verrou original, stat sommet, HEAD et deux blobs exacts, arbre propre, absence remote/alternates, ownership intégral, inventaire PATH Python/uv sans installation. Puis comparaison Quant. Marqueurs attendus PASS_SCOPE_DEDICATED_SOURCE_VERIFIED, PASS_POST_BOOTSTRAP_CHECK, VERIFY_EXIT=0. Pas de code Hermes exécuté. Retour Desktop Commander « Not run yet: this command is waiting for the user to confirm it. » ; review_device_call effectué avec arguments exacts ; awaiting_user. BLOCK_TECHNICAL_CONFIRMATION_BOOTSTRAP_VERIFY. Ne pas relancer la création. Pas de PASS_HERMES_ISOLATED_SOURCE_BOOTSTRAP sur cette seule preuve ; ancien témoin --help offline non exécuté, isolation OS complète et egress non qualifiés. Le feu vert couvre la préparation, pas un runtime.
 
## Lot 4 — L09A passation indépendante
Nouvelle branche builder/l09a-temporal-delivery-20261212, HEAD 244a107473b45817f4acd8ad99bd74f251cdf38c. Commit déclare candidat 2b84d604312959ab8481454d265dbf687d3fb74b, livraison seulement. Tree Git non tronqué : evidence/lot-09/builder-temporal-delivery/livraison-L09A-temporelle.tar.gz, blob 9b72aa4d82005bdfe3de818d1f0fb9a918bd28e3, 9765 octets. Octets récupérés via fetch_file base64 et décodés dans le calculateur JS ; signature gzip 1f 8b 08 ; SHA256 recalculé d9a9c76a6def9fa31b739726e8f65eafcf6f366b7ef2cc7a0b6d869fc2f0c7fa = digest du message de livraison. Autotest SHA256 abc réussi (ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad). PASS_SCOPE_ARCHIVE_DELIVERY_IDENTITY uniquement ; archive non extraite, code non exécuté, pas de recette ni indépendance fictive. Reviewer L09A peut récupérer le blob exact depuis ce commit. Candidat déclaré par Builder, pas vérifié comme contenu par coordinateur. Aucune intégration/promotion ; rôle reviewer réservé. Autres branches vues inchangées.

## Reprise
Confirmer le panneau de vérification déjà présenté ; récupérer résultat de cet appel sans le rejouer, consigner le premier test en échec ou les marqueurs réels. Pas de nouveau clone ni compte. Après cette vérification, isoler le témoin --help historique/non exécuté et toute vérification egress nécessaire selon périmètre OWNER. Toolchain verrouillé Python 3.14.9+20261021 / uv 0.13.5 reste BLOCK_TOOLCHAIN_PINNED_NOT_DEMONSTRATED, téléchargement/installation non admis. M02 réel, M03, promotion toujours BLOCK ; L09A archive disponible pour reviewer, aucun double travail. Revue indépendante bootstrap UNKNOWN. Facturation Oracle UNKNOWN. STOP sur gate technique et limites du mandat, aucune activité asynchrone lancée par le coordinateur.
