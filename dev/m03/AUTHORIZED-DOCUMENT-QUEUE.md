# Une demande documentaire autorisée dans la file native (DEV)

Le chemin n'est plus réservé aux demandes de test : un contrôleur configuré
peut désormais inscrire et traiter **une demande documentaire bornée, signée
par le propriétaire**, dans les tables native existantes
[Store](../../jarvis/core.py) → [Supervisor.cycle](../../jarvis/supervisor.py)
→ [daemon.serve](../../jarvis/daemon.py). Il ne crée ni deuxième file ni dépôt
de tâches parallèle. Le chemin historique des fixtures reste inchangé pour
l’appelant ; une tâche documentaire n’y est jamais revendiquée ou terminée.
Un réveil configuré traite aussi une tâche ordinaire déjà admise quand la
voie documentaire est vide, sans fabriquer de nouvelle fixture.

## Recette minimale reproductible

Depuis cette branche, avec Git, SQLite/Python 3 et OpenSSL 3 sur Linux :

    python3 -B -m unittest -v tests.test_m03_authorized_documents

Le test principal génère exclusivement sept fichiers de texte synthétiques,
couvre un HEAD différent du commit autorisé et préalimente un miroir Git nu
local. Il crée deux clés Ed25519 distinctes, simule le dépôt par un processus
propriétaire et attend qu’il ait pris fin. Le worker est lancé dans une
nouvelle session, sans terminal interactif, et il ne voit plus ni la clé
privée de dépôt, ni une requête éphémère. Le vrai daemon ouvre la même base,
réclame la tâche, relève sept sources et recommence la lecture des octets pour
vérifier le résultat sous **le même bail**. Il écrit un seul reçu vérifié.
Une authentification distincte du destinataire permet de relire ce reçu en
nouvelle session. Un second dépôt signé identique reste sans effet. Exemple
de résultat : **7 pièces, 14 requêtes littérales, 7 requêtes avec occurrences,
7 lignes distinctes, 14 occurrences**, une seule tentative.

Ce que les refus contrôlent : signature manquante ou mauvais signataire,
mauvais projet/destinataire/service/commit/blob/chemin/terme, fichier manquant,
blob existant mais attribué à un autre commit, approbation expirée, état STOP,
reçu d’observation falsifié même avec sa nouvelle empreinte, base remplacée,
canal historique et mise à jour ordinaire ne pouvant pas terminer ce bail.
Une tentative interrompue ou expirée est bloquée, jamais rejouée. Une erreur
de vérification ne produit ni DONE ni reçu publiable.

## Contrat et frontière d'activation

- Politique lue au démarrage depuis une configuration locale de confiance,
  distincte du message entrant : projet, identité stable du propriétaire,
  destinataire, audience du service, dépôt/commit, sept chemin–blob–SHA256–
  questions, UID non-root et identité de fichier SQLite. La projection
  [du plan L06 épinglé](../m04/plans/L06-capture-f4c015a.json) confirme
  l’ensemble réel à configurer sans ouvrir ses sources ou préautoriser son
  exploitation. L’essai, lui, utilise des identités et des octets fictifs.
- Seul un acteur qui possède la clé du producteur signe l'admission. Le
  destinataire signe séparément une demande de restitution. Sur le fil :
  JSON canonique UTF-8, enveloppe `claims`/`signature`, domaine
  `jarvis-m03-authorized-documents/v1` suivi d’un saut de ligne, preuve
  Ed25519 et durée signée au plus égale à une heure. Les clés privées ne
  font pas partie de l’instance de service et ne sont pas publiées.
- La demande prend un identifiant déterministe pour sa portée et n’ouvre
  qu’une tentative. En cas de perte du bail, l’approbation existante ne
  permet pas de rejouer l’ancienne demande. Un nouveau besoin après arrêt
  ambigu relève d’une procédure explicite de résolution ; cette version ne
  promet pas de prouver qu’un disque n’a jamais été restauré en place.
- La preuve M04 recalculée concerne des **faits littéraux bornés**, pas un
  sens métier vérifié par Qwen. Le résultat destiné à la présentation porte
  des compteurs expurgés ; il expose ni noms de fichiers ni passages, ni
  signatures. La base du service et l’identité de sa lecture restent privées.
- En service réel, restent à brancher les deux clés publiques à des
  identités effectivement établies et leurs canaux privés, à installer le
  worker non-root avec sa base privée et son dépôt local préalimenté, puis
  à exécuter une première fois le lancement autorisé avec terminal fermé.
  **Aucun accès, lancement ou déploiement Oracle ni lecture des sept pièces
  réelles n'a eu lieu dans cette livraison.** Le canari modèle/outil Oracle
  est indépendant de cette preuve documentaire.
