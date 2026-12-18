# M03 DEV · retirer une demande devenue obsolète, sans arrêter la mission

Le mandat S02/T5 demande de retirer une ancienne décision avant son effet sans effacer les acquis ni bloquer le projet voisin. Le Store signé #140 savait bloquer un projet complet et éviter le rejeu, pas retirer **le seul ticket ancien** sur changement d’objectif.

Le propriétaire du ticket peut signer un retrait de son admission précise. Le wire est séparé de l'admission et de la consultation, lié à la même audience, au même projet et exactement à l'empreinte d'origine enregistrée par le Store. Un autre destinataire, un autre engagement de même forme ou un retrait arrivé à échéance ne modifie rien. L'ancien wire d'admission ne peut pas rouvrir le ticket. Un nouvel objectif éventuel nécessite sa **propre** demande signée : aucune réadmission ni preuve de priorité déduite automatiquement.

| Point où le Store constate le retrait | Résultat |
|---|---|
| Demande en attente | Aucun bail ni lecture ; tâche retirée, un événement durable, tentative 0. Le projet reste actif. |
| Bail déjà pris | Génération invalidée ; état « effet inconnu », pas de reçu, pas de rejeu. Une tâche indépendante peut suivre avec sa propre signature et l’origine historique conservée. |
| Travail déjà terminé | Aucun faux succès d'annulation ; le reçu historique exact reste lisible sous ses droits, mais son ancien avis, ses renvois et tout calcul différé fondé sur cet avis sont retirés. |

[Reçu synthétique](evidence/document-objective-withdrawal.synthetic.json) : le résultat d'un prérequis effectivement terminé reste lisible octet pour octet ; retrait de l'ancien sujet avant bail ; le projet voisin et la nouvelle demande du premier projet aboutissent sur leurs baux signés séparés. Le contre-test retire le sujet réel en cours dans le banc, après une vraie vérification mais avant remise ; le résultat n'est pas commité, aucun crédit ni rejeu. Le STOP global reste inchangé pendant un retrait et empêche le travail tant qu'il est actif.

Commandes : `python3 -B -m unittest -q tests.test_m03_document_withdrawal` et `python3 -B -m tests.test_m03_document_withdrawal --receipt`. Couvre le retrait et la continuité d'un sujet exact seulement. Ce n'est pas une qualification T5 complète (pas de versionnaire global d'objectifs ni de campagne gelée), ni un canal de commande : aucun endpoint, clé, réseau, Oracle ou iPhone. Aucun déploiement, effet partagé ou geste du propriétaire.


## Consommation par le vrai producteur d'avis M04

Le banc compose le code M03 avec le [producteur M04 exact 07ca3e2](https://github.com/fahimahmedb/JARVIS/blob/07ca3e2f8f03381d481637343cba423905c8ade3/jarvis/authorized_advice_wake.py) et son fixture contrôlé (blobs `dca6907e…` et `9b59c7e…`), sans écrire ni remettre à jour la branche M04. Trois cas ont réellement exercé l'arbitre, le lecteur M04 et la relecture. Le nouveau sujet est dans le **même projet**, sous une signature distincte ; pas de STOP caché.

1. [Retrait après la préparation mais avant le commit documentaire](evidence/document-objective-withdraw-advice.synthetic.json) : le candidat existait, mais pas de reçu ou d'avis ancien. Pas de rejeu ; la nouvelle demande aboutit et son renvoi privé est résolu après retrait des sources.
2. [Retrait entre le commit documentaire et le scellement de l'avis](evidence/document-objective-retire-at-seal.synthetic.json) : l'ancien reçu existe réellement et reste lisible ; aucun compagnon d'avis ancien n'est publié. La nouvelle demande du même projet garde sa conclusion.
3. [Retrait après publication locale du compagnon](evidence/document-objective-retire-advice.synthetic.json) : le reçu et les octets du compagnon restent intacts ; un nouveau verrou ne peut relire que les comptes et ne peut pas reprendre une base d'avis capturée avant retrait. Le renvoi du nouveau sujet reste disponible.

Recette : extraire **uniquement** `jarvis/authorized_advice_wake.py` et `dev/m04/two_project_advice_schedule_fixture.py` de `07ca3e2f8f03381d481637343cba423905c8ade3` dans une arborescence séparée. Exécuter `python3 -B -m dev.m03.document_withdrawal_with_advice <arborescence-M04>`, puis les modes `--retire-at-seal` et `--retire-completed`. Le script refuse tout autre blob. Ce sont des exécutions locales distinctes, pas trois phases d'une même activation ni une preuve de livraison M05.

[Réponse différée](evidence/document-objective-retire-deferred.synthetic.json) : un vrai processus enfant, sans accès au dossier et sans verrou de la file, a retourné une proposition de fixture bien formée après le retrait signé. Le vérificateur de la question actuelle l'a refusée ; une nouvelle signature sur l'ancien sujet ne réarme pas l'avis. Le même reçu reste consultable, une tentative, aucun deuxième bail ni appel réel au modèle. Recette : `python3 -B -m tests.test_m03_document_withdrawal --deferred-receipt`.

## Dernier bord local : remise M05 et contrôle d'assemblage

Le [reçu M05 local](evidence/document-objective-retire-native-frame.synthetic.json) emploie `NativeRelease` à `91151350b37b713eacd14fbbbcde68ae4c848123`, sans changer ses octets. L'avis ancien était déjà préparé. Le retrait arrive avant la remise : cette préparation ne peut émettre que les **faits autorisés**, résultat distinct d'une vue indisponible. Aucun ancien renvoi, pas de réémission avec le même objet préparé. Le cadre du nouveau sujet du même projet ne change pas. Le même reçu ancien reste consultable avec le droit de lecture courant. Pas de socket, HTTPS, Safari, iPhone ou Oracle. Que le rendu ancien ait l'empreinte visuelle connue `596b00…` ne rend pas les reçus ni les activations identiques : celui de ce banc est `91a7256b…`, et ce n'est pas le reçu natif d'Oracle `7290a188…`.

Ce banc épingle ensemble les deux modules M03 du retrait (`authorized_documents.py` et `authorized_advice_readback.py`) et les quatre modules M05 réellement chargés. Un mélange avec le lecteur M03 précédent est refusé **par le préflight de la recette**, sans l'importer ni produire de cadre. C'est une condition d'assemblage pour un futur usage, pas une activation : on ne crédite ni un ancien paquet M01 ni un ancien service de ce garde.

Recette : conserver l'arborescence M04 exacte ci-dessus. Extraire de `91151350b37b713eacd14fbbbcde68ae4c848123` les trois sources `native_release.py`, `render_lease_document_check.py`, `documentary_advice_view.py` sous `dev/m05/lease-readback/`, et `dev/m05/mobile_readback_response.py`, dans une arborescence M05 séparée. Exécuter `python3 -B -m dev.m03.document_withdrawal_native_release <arborescence-M04> <arborescence-M05>`. Options de contre-test : `--prior-advice-readback <copie-code-seul-de-jarvis/authorized_advice_readback.py-au-pin-8090572>` ; le module précédent n'est pas exécuté.
