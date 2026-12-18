# M03 DEV · poursuivre un travail indépendant quand un effet reste inconnu

Mandat M03 publié, blob `c8e797b91226ddbe0eb9c897eef21377a2640f34` ; base du lot `b53457e252edeca0593636f8f39eb6b783b6da8a`. Le nouveau tour multi-projets laisse déjà finir un travail voisin. Ce raccord traite le delta suivant : permettre à un contrôleur de relier explicitement un travail suivant **séparément signé**, sans rouvrir ni créditer le travail devenu incertain.

La PR #99 est encore un brouillon sur un autre flux : son transport GPT-OSS et sa variante de statut ne sont pas repris. On garde le principe T8 d'une alternative indépendante, mais un périmètre plus étroit et observable : A est déjà un traitement documentaire natif en quarantaine après STOP ou expiration ambiguë d'un bail, sans reçu ; B est une demande signée pour un autre projet. Ni texte libre à envoyer, ni modèle, ni changement d'état, de droit ou de fichier de A. Ce mécanisme ne remplace ni l'escalade propriétaire ni l'acceptation d'un travail hors autorisation.

- Le contrôleur relit le motif, la tentative, la génération et l'origine authentique de A. Une signature historique vérifiée ne renouvelle aucune permission de lire A.
- La demande B, avec son propre périmètre, sa propre signature et son échéance, suit la fonction d'admission existante. Le même Store écrit dans une seule transaction l'admission de B et le lien expurgé au contexte A. Rollback de ce lien ne laisse aucune admission. B déjà admise ne reçoit ni seconde tâche ni nouveau lien.
- Le processus de travail ne reçoit que les directives habituelles des deux demandes et des clés publiques. Il traite B sous un bail à part. A reste « effet inconnu », avec sa tentative historique, sans reçu et sans rejeu. Aucun deuxième journal ou état ajouté.

[Reçu synthétique](evidence/document-alternative.synthetic.json) : STOP de A, écritures durables puis clés du signataire retirées ; un **processus détaché distinct** termine B. Le lecteur autorisé retrouve le reçu B à son empreinte exacte. Un lien, deux tâches dans le même Store, une tentative chacune, un seul reçu (B). Le cas expiration et échec d'écriture du lien est testé en plus ; signature incorrecte, contexte périmé, STOP global et expiration pendant vérification gardent la file intacte.

Tests ciblés : `python3 -B -m unittest -q tests.test_m03_document_alternative tests.test_m03_authorized_schedule`. Reçu reproductible : `python3 -B -m tests.test_m03_document_alternative --receipt`. Bloc partagé testé aussi avec la suite d'admission et de reprise. Prochain consommateur : revue indépendante M06 du lien entre le contexte ambigu et la nouvelle tâche, pas une notification utilisateur ni un canal de livraison.

Ni Oracle, ni M05/iPhone, ni permission, ni travaux réels, ni modèle, ni dépense. Aucune mise en service ou action propriétaire.
