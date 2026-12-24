# M06 — journal de bord de la reprise du 24 décembre 2026

Branche dédiée `dev/20261224-vultr-m06-recette`, base `f133dc777404acd6ca827fddc4e7d1a28b7bf9ef` (JARVIS main, PR154, candidat non qualifié); JARVIS-recette Claude `f828e52d07d083bbd8ca9479cc34516cb68b5ab8` lu. Aucun changement de main/recette, production/Oracle, configuration/paiement, ni nouvel appel d'inférence. Autorisation OWNER : publication de livrables isolés, sans secret ou données privées; branche candidate seulement. Ne pas exécuter un déploiement depuis cette branche.

## Lot 1 — réadaptation BA/MOA et contrôles indépendants

Mandat produit complet préservé; Vultr Free est un moteur candidat de JARVIS, pas le produit ni une route de secours autorisée. Main/docs/03_SFD, CAPABILITES, ROADMAP, M06 ARCHITECTURE, RECETTE et BA_L10_EXPERTISE exacts; 50 clauses adaptées individuellement avec source SHA/blob/lignes, parcours, cible, contrat données, critères positifs/négatifs, limites et dépendances. Sont conservés I1–I7 (parent I7 L36 rendu explicite sans gonfler le nombre d'exigences), I7.a–h, R1–R8, T01–T16, F16/17/24/25/29/30, mandat/jalon/roadmap. **Status UNKNOWN / design cible**, aucune promotion. Générateur local `build_m06_ba_delta.py` lit des objets Git épinglés sans checkout ni fetch. Delta est consommable par PM sans remplacer les textes originaux.

Contrôle de la matrice PM en scratch : 609/609 clauses historiques et valeurs source/acceptance/dépendances + 3046/3046 mentions non arbitrées préservées, 422/422 clés canoniques couvertes, 187 supplements non automatiquement équivalents, 13 divergences matérielles conservées, 19 cadrages UX. 144 responsables à réconcilier dans la matrice consultée; zéro qualification produit induite. Contrôle du graphe M05 : 44 SFD, 184 vues/états, 769 actions, 628 traces uniques; 180 accessibles par actions depuis H01, quatre états d'événements explicites (404, retour foreground, erreur intégrité, liste vide). C'est la conception, pas une app physique validée.

Les essais historiques de qualification directe du moteur (synthetiques) sont conservés sans les republier dans un dépôt public : 16 requêtes reconciliées, strict 6/12 et sémantique complète 11/12 +1 partiel. Les tests de format et la durabilité restent ouverts; pas de soldes, identifiants fournisseur, requêtes/réponses, archives privées ni données utilisateur publiés. Le lecteur indépendant a éprouvé les invariants d'intégrité et de preuve hors ligne, pas un test de production.

## Lot 2 — contre-épreuves techniques et corrections en cours

- Transport initial: refus route payante nominal; contre-exemples de champs auxiliaires d'usage manquants, index SSE booléen et cache explicitement null. Les trois corrections ont été revérifiées sur sources candidates exactes, 8/8 contrôles, délai mur d'un sous-processus fictif de deux secondes interrompu en environ 0,15s. Pas d'annulation remote démontrée ni ouverture live.
- Raccord natif initial: contre-épreuves de perte liaison de route avec fallback local, reçu faux projet/bail, état de clôture REFUSED/tronqué, absence de limite de cadence, et réécriture arbitraire du résultat par validateur. Cinq témoins reproduits en isolation, corrections re-testées 5/5 sur candidat distinct. Toute preuve de restauration et convergence des branches reste à qualifier séparément.
- Lecteur de durabilité: aucune veille passive, mesure future des fenêtres de travail utile et des sorties générées sur 31 jours; mocks, auto-attestations, dates disjointes, heure non observée, facture inconnue, doublons et effet inconnu ne prouvent jamais SLA/production. 24h/7j/30j native et 31j observés du moteur sont distincts.

**Prochaine preuve utile** : adapter la restauration froide au journal des effets distants, vérifier indépendamment le candidat corrigé, et réconcilier la nouvelle conception de mode vocal/animé avec les droits et la continuité (sans capture/audio réel ni génération). Une qualification réelle nécessite une autorisation distincte, les sources et preuves exactes, tests métier et appareil physique admis; aucune activation ici.

Skills utilisés : JARVIS agentic execution v3 chargé, catalogue complet 225, références canonical project-recovery/development/testing/evidence-validation/security/zero-cost/business-analysis/delivery; capacités C01 (skills), C02 (coordination), C04 (terminal/tests isolés), C05 (lecture GitHub et publication branche dédiée), C07 (artefacts exacts). Aucun accès live modèle/compte ni ressource payante.

## Lot 2 bis — réparation recette F24, candidat à raccorder

Contre-épreuve reproduite sur clone du raccord natif : la restauration froide déclarait sa copie vérifiée malgré altération du journal d'effets du moteur et laissait une autorité IA distante non révoquée. STOP restait présent ; aucune activation n'a eu lieu. Le diff proposé est minimal et conserve les reçus originaux. Il vérifie la cohérence du mode/liaison, l'intégrité de chaque reçu fort, refuse un effet encore réservé/envoyé ou un schéma partiel, conserve les effets UNKNOWN sans rejeu, révoque les autorisations distantes et met les comptes en quarantaine dans la copie uniquement.

- Prérequis exact du patch : qualification_restore.py SHA-256 `050bb24cb32ee21fb27402950728ee68e0938f0b8763b913e464f163d3864b54`; engine_boundary.py `9487f48db4fadca7b1056da8e88edd6ae0be3db02885247e35ef89586f7f9fb6`; chat.py `53c3f29b9a375b58e19b06baf5535be5ceeea8034c1cd45fc29df1cf36d1a709` du candidat M03.
- Candidat corrigé qualification_restore.py SHA-256 `ac52b909d10adc588096d57473f91daf86a6ec930a82000ef553b9cd5b8dd4b8`. Cinq cas ciblés (nominal, reçu modifié, liaison supprimée, UNKNOWN, SENT) et treize historiques froid/citations/expérience : tous réussis sur profil synthétique en isolation. Pas de socket, de modèle réel ou de déploiement.
- Pour rejouer : sur copie isolée du raccord natif exact, contrôler les SHA, appliquer `qualification_restore_engine_delta.patch`, placer le test synthétique `test_restore_repair.py` dans deploy/conversation à côté de test_engine_boundary.py, lancer ce test avec le runtime Python compatible du projet et son chemin des modules locaux. Refus de la version si un SHA diverge. Le patch seul n'est pas une fusion ni une preuve de consommation par M03.
- Reste F24 : chiffrement, sauvegarde hors hôte réelle, restauration sur cible froide et reprise conforme aux droits après activation distincte. Aucun effet de production.

Skills du lot : agentique@3, catalogue 225 complet, refs development/testing/evidence-validation/security/delivery; capacités C01/C04/C05/C07.

## Lot 3 — compléments SFD, mode vocal, réemploi des preuves

47 compléments M06 adaptés sur clés originales, parent I7 rattaché à sa ligne existante. 78 références primaires, 77 plages validées et une plage historique hors borne conservée comme écart; aucun fait source ni critère d'origine écrasé. Le reçu privé conserve l'intégralité exacte, la projection publique retire références/observations privées et anonymise clés de domaines; elle n'est pas la matrice PM ni une qualification. Cible UNKNOWN. 

Recette indépendante du mode immersif : voir VOICE-RECETTE-M06.md, oracle/test stdlib 15/15, 4 800 transitions déterministes et 7 mutations invalides. Aucun audio, microphone, interface physique ou modèle réellement appelé. Voix/texte restent sur même admission/reçu natifs, TTS local distinct du STOP, revalidation et relecture fraîches après reprise. 

Étude des options OSS : OSS-M06-OPTIONS.md. Préférer enveloppe existante; le raccord GPG de la copie froide a rencontré rc2 gpg-agent, aucun résultat chiffré acquis et aucune installation. Conserver cette contre-épreuve. 

Raccord commun v3 consommateur: manifeste épinglé, 92/92 octets/modes, 39/39 pins auteurs, zéro entrée supplémentaire ou lien. Le patch F24 et les cinq contre-exemples natifs réparés repassent 5/5 chacun sur copie isolée exacte. L'ancien témoin volontairement conçu pour reproduire le faux succès F24 échoue désormais au refus prévu. Cela prouve consommation en DEV isolé seulement; ne pas en déduire déploiement, recette réelle iOS, preuve hors hôte, endurance, qualification finale ou disponibilité contractuelle. 

Skills : agentique@3, catalogue complet 225, business-analysis/testing/development/evidence-validation/security/deep-research/delivery/zero-cost; C01/C02/C04/C05/C07. Aucun effet réel.
