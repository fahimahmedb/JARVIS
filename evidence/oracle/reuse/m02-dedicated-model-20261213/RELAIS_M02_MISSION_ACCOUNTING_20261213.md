# M02 — relais : coût de mission et oracle de diagnostic HTTP, 2026-12-13

## Périmètre et état
Mandat OWNER de reprise et optimisation. Base main 24c71dcd3c191f68785f18652f8184215050cb41 ; MANDAT 35bc114d3f9a5f01dda3ac214353ab773109289d, AGENTS 00c4fa2fdc99781629b9a4ad7b0244f639c7aa35, ROADMAP 5acf037462fd33c29af5c11c6bb14769a6a65a80, ETAT 8d26e98fd9c6b80328240de7f59c47c928372050. Dernière publication M02 identifiée 2dbcbe8c470f6064fe40ec54f77f09389afdb724. Candidat diagnostic 3ae75f44fffb669393253b4eebd1022dc8add0f3 non qualifié ; aucun résultat terminal nouveau publié dans main à cette base. Connecteur Desktop Commander : No active sessions sur ARM et Mac, constat de visibilité seulement ; génération/intentions du fil antérieur UNKNOWN, aucune réservation exclusive démontrée. Ne pas relancer Oracle/Mac. Lot indépendant hors modèle, sans effet sur ces machines, sans modification de QA, du candidat, des critères, d'ETAT ou d'un fichier partagé. Branche isolée, pas de promotion.

## Mesure de mission complète à partir des preuves publiées
Sources primaires :
- d00c6e9b414171df5ad04dff1cd30f4418b2e358 / native-exclusive-arm-cold-outer.log, blob 876704a4fc8f733312dc3bd224f52d2f6146b3d4.
- a03f035539e4a7d471adfb4c6dc7766c32b3e131 / community-diag64k-outer.log, blob e019155053996a5a8c0191356d1b29b29029b95c.
- 5580b335292eaa5aa4c54371ebfcd42d434b69ad / metadata-denial-outer.log, blob 163847bba4178342658638c1403b6f7bc02713bc.

Calcul effectivement exécuté en JavaScript dans le relais, lecture des fichiers au SHA de base via GitHub. Aucun modèle, aucun nouveau benchmark, aucun agent de revue distinct. Réemploi de la preuve métrique Mac d008886a45e4f3911341b32f027fd60507b2f699 ; nouveau périmètre : décomposition monotone de bout en bout, non répétition de son test.

Temps monotone du START preflight au END cleanup = 307.798018139 s (le reçu historique donne 307.91 s pour le runtime externe ; bornes différentes, ne pas confondre). Sous-phases non additives si imbriquées :
- copy_inputs : 160.697729690 s, 52.208825% de la mission.
- prepare_envelope : 5.804852 s ; transient_execution : 125.122488484 s ; cleanup : 0.149950795 s.
- model_child : 115.475478747 s ; startup : 9.045688872 s ; hermes_dev : 103.560197095 s.
- API : 67.036 + 17.948 = 84.984 s (27.610314%) ; prefill 68.640511 s ; decode 16.328630 s ; autre API 0.014859 s. Hors API : 222.814018139 s.
- 927 tokens réellement préremplis, 86 générés ; second tour 871/954 tokens cache (91.299790%). 844 tokens froids au premier tour, 83 nouveaux au second.
- CPU service 189.199 CPU-s sur 115.532 s de service = 1.637633 coeurs moyens ; pic 4.3G affiché, swap nul, min hôte 6626140 KiB. Energie physique, CPU hors unité, parallélisme distribué et charge humaine UNKNOWN.
- Deux HTTP 200, vrai handler/callback, résultat exact et cleanup PASS. Qualité : un cas DEV synthétique, pas C2 ni INT. Pas de preuve de qualité générale.
- Débit prefill ratio 13.653579662/3.514567625 = 3.884853 ; decode 5.178553653/1.507062177 = 3.436191. Ancienne requête minimal 382 tokens vs nouveau natif 844 ; conditions différentes, pas benchmark apparié, pas estimation causale.

Contrôles de cohérence exécutés 9/9 : deux réponses, deux HTTP200, cache premier nul, somme cache+nouvelles entrées second correcte, cleanup, somme API 84.984, décomposition API non négative, écart runtime externe/monotone <0.2 s, route exit0. Méthode reproductible : extraire M02_PHASE et monotonic_ns entiers (BigInt), soustraire avant conversion en secondes ; parser JSON des DEV_WIRE_RESPONSE ; sommer timings.prompt_ms et predicted_ms divisés par 1000 ; vérifier usage.prompt_tokens = cache_n + prompt_n au second tour. Ne pas sommer les sous-phases imbriquées.

## Décisions d'optimisation, sans changement de runtime
1. Conserver 4B, 2 threads, q8_0, profil natif démontré ; pas de promotion sur cette base. Si les API étaient deux fois plus rapides à qualité identique, la mission tomberait arithmétiquement à 265.306 s, soit seulement x1.160 ; gain maximal théorique si copie nulle et reste inchangé x2.092, non réalisable démontré. Priorité au réemploi des entrées au sein d'une même campagne déjà admise, si le contrat le permet : conserver un seul chargement transitoire, pas de copie persistante nouvelle, pas de contournement mode600/réserve/disque/RO, ne pas modifier la recette initiale figée. Mesurer chaque cas froid et nettoyer/réinitialiser état/cache si requis ; ne pas assimiler cache chaud à C2 froid. Pas d'augmentation silencieuse des délais.
2. Cache naturel inter-tours déjà démontré ; conserver. Amorçage artificiel a précédemment échoué (OOM, e3f1808ee3ba6b29b305fd88275577ed496391f5). PARK jusqu'à preuve de bénéfice de mission à conditions comparables après C2. Aucun nouveau modèle ou stockage.
3. Réutiliser M01 1fa506661d1b1d66fd0a3cc29681d35830df43de : garde deux tours 27/27 avec compteur substitut ; 63995 tokens bruts natifs sans tenseurs, pas rendu exact ni inférence. Contrôler corps chat réel et budget continuation avant campagne longue ; débit court ne prédit pas durée longue.
4. ARM inférence unique ; AMD tâches légères seulement lorsque identité/admission/STOP effectifs permettent ; Mac facultatif, pas de dépendance de production. Pas de nouveau dispatcher ni infrastructure. Les mesures de mission doivent inclure préparation, inférence, erreurs, retries, oracles, reprise, nettoyage, CPU, mémoire, temps humain ; UNKNOWN si non instrumenté. Optimisation après QA à qualité non inférieure et aucune violation critique ; même sujet, famille/partitions, prompts, outils, oracle, budget, cache et ordre contrebalancé lorsque cela modifie une décision. Ne pas rejouer le corpus final pour optimiser.

## Diagnostic HTTP : contre-exemple et test de l'oracle minimal
Source candidat exact blob 71d3825b73fb918b298e1b407f1843d7d27dcca5. Condition existante : need(bool(attempts) and not calls and not callbacks,"DIAG_SCOPE"). Elle accepte toute liste non vide, même GET seuls. Ancien journal PID833241 montre quatre GET interdits, un POST interdit et exception de thread ; le marqueur de diagnostic n'est pas preuve que les GET sont supprimés. Candidat explicite ollama_num_ctx=65536 est seulement préparé. Ne pas relancer le diagnostic ou modifier le harnais dans ce relais tant que lot potentiellement pris.

Test de prédicat effectivement exécuté en JavaScript sur la trace publiée extraite par /^DIAG_HTTP_DENIED (\[.*\])$/gm et neuf cas construits. Modèle du prédicat (pas un changement de code Hermes) :
```js
const expected = ["POST","http","127.0.0.1",8081,"/v1/chat/completions"];
const strict = (rs, handler, callback, transport, terminal) =>
  rs.length === 1 &&
  JSON.stringify(rs[0]) === JSON.stringify(expected) &&
  handler === 0 && callback === 0 && transport === 0 &&
  terminal === true;
```
Résultat : 10/10 attentes. Trace historique 4 GET + POST refusée ; unique POST attendu + aucun effet + terminaison attestée accepté ; absence de requêtes, GET seul, POST dupliqué, port différent, callback, handler, transport effectif, absence de terminaison : refusés. Les compteurs synthétiques sont des entrées de test, pas des observations runtime. L'ancien prédicat accepte la trace historique si handler/callback vides ; contre-exemple déterminant. Pour le diagnostic réel, attester indépendamment les compteurs, le refus avant transport et la terminaison attendue dans le thread, sans transformer une exception masquée en succès ; garder garde HTTP originale inchangée. Aucun PASS runtime accordé au candidat.

## Reprise
BLOCK_REAL_M02 et verdict INT inchangés. Activité ancien fil UNKNOWN ; attendre une preuve de fin/cession du lot, pas une simple absence de session visible. Prochain geste : réconcilier terminal de 3ae75f44... ou obtenir réservation exclusive ; si non exécuté et libre, durcir son oracle minimal, exécuter diagnostic sans modèle, puis recette QA originale et preuves C2/INT. Si ancienne génération publie un résultat, réceptionner ce résultat sans rejeu. Ce lot n'attribue aucune permission ni indépendance de qualification. Zéro coût additionnel engagé, aucune commande Oracle/Mac, aucune inférence, aucun changement de droits, protection, service, seuil ou ETAT. Reçu sur branche isolée ; main non promu.

## Lot indépendant suivant — test des fonctions natives de configuration (13 décembre 2026)

HEAD main de reprise ada9e70eb0c5667ad02f05d4b445f94efd9d6c1b, ETAT blob 8a86af048d39bd94414b5ce3d1dfda5c2af7b58b ; M02 inchangé, aucun nouveau terminal publié pour 3ae75f44. Réemploi de la branche du relais, sans modification du candidat Oracle ni du collecteur QA. Ancien fil potentiellement actif : UNKNOWN, pas de réexécution.

Source publique Hermes exactement au pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64 : [agent_init_ollama.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/agent/agent_init_ollama.py). Blob b93af6a3f128c6acc0702c39a7dab21e4c62ee86 ; SHA256 169e31b5b6c0164c394e59e37dec5783ab466f4e2dce764c3befa10a155aa0d0, les deux recomputés et concordants avec le reçu historique. Source native copiée dans le bac à sable du relais, aucun accès Oracle/Mac. Test [test_native_ctx.py](test_native_ctx.py) blob 8b480aabd2335922d56926861269b497c80f4b57, SHA256 04ba6e9f9efebdf11f2021fc2acaa8f150c7eb53bf984dda7f07f8664ec5b3d9 ; [journal brut](native-ctx-unit-test.log) blob d9997956d641c8acb1d3549136d714b16a01a1af, SHA256 52bbfe3e3cba58314285339a9fa1fe3ccd3e0264a95115e8585c10923e5f5b61. Commande réelle Python 3.13.5 : python -I -B test_native_ctx.py PATH_TO_PINNED_SOURCE. 14/14 OK, 0.018 s, exit0. Dépendances locales _ra, query_ollama_num_ctx, is_local_server et compresseur simulées ; source native non modifiée. Ce n'est pas le diagnostic complet 3ae75f44, ni une recette, ni une preuve de transport/agent réel.

Résultats :
- Entier 65536 explicite (égal au contexte demandé) : ni détection de serveur ni query metadata appelée par cette fonction ; la chaîne observée dans le journal historique est donc évitable au niveau de ce composant.
- Contre-exemple matériel : override non convertible 'bad' déclenche query, et le résultat simulé 262144 n'est pas plafonné à 65536 parce que _override n'est pas None. Valeurs explicites 0, -1, True (converti en 1), 131072 acceptées au niveau natif sans détection ; le contrôle de seule absence GET ne prouve donc pas le contexte attendu.
- Compresseur simulé initial 262144 : update_model demandé à 65536 ; initial 32768 : pas d'expansion. Ce test prouve l'appel, pas l'état réel du compresseur.

Décision : lors de la reprise du candidat, exiger configuration effectivement chargée de type int exact (pas bool), 65536 cohérent avec /props observé, _ollama_num_ctx=65536, fenêtre effective du compresseur constatée et garde de budget M01 ; conserver oracle de trace strict, vérifier le POST attendu. Pas de modification upstream ou patch de protection ; aucun assouplissement du collecteur. L'intégration et l'inférence restent NON_EXECUTED. Aucune acquisition, dépense, changement de droit, activation ou qualification INT. Les preuves synthétiques sont distinctes du test réel. Prochain geste inchangé : obtenir terminal ou exclusivité du lot QA, ne pas dupliquer. Pas de promotion main.

## Lot suivant — correction exécutable du diagnostic sur branche isolée

Main observé ada9e70eb0c5667ad02f05d4b445f94efd9d6c1b ; dernière trace QA M02 inchangée à la reprise. ARM : inventaire de processus via connecteur (181 lignes), aucun processus Hermes/llama/M02/M03 identifié ; session active absente. Ce n'est pas une réservation du lot, et l'ancien fil n'est pas prouvé arrêté. La garde originale vérifie UID994 et unités actives avant préparation mais ne constitue pas un claim atomique inter-fils. Ne pas relancer le candidat original ni le modèle en l'absence d'exclusivité.

REPAIR sans mutation du candidat original : variante [explicit-context-denial-relay-dev.py](explicit-context-denial-relay-dev.py), blob 562a7860cd4fbadc192f9eaec4becd08a4b4dd62, dérivée exclusivement de 71d3825b73fb918b298e1b407f1843d7d27dcca5. Trois deltas circonscrits : remplacement de la fin de DEV_SCRIPT, pin natif agent_init_ollama.py b93af6a3f128c6acc0702c39a7dab21e4c62ee86 ; ajout d'une fonction de vérification du journal intégral et emploi à la place du seul marqueur positif. Enveloppe, limites, identité, isolation, montage RO, refus réseau et nettoyage originaux conservés. Le collecteur de recette QA et ses seuils ne sont pas modifiés. Ce diagnostic reste sans modèle ni serveur, sans inférence.

Le [fragment intégré](diagnostic_tail.py) blob 0dcfb3f5abebb8b27f5a66c62097280afc8e3322 exige configuration effective et valeurs du compresseur égales à 65536 (int exact, pas bool), un seul POST sur route attendue, zéro handler/callback, une terminaison explicite du thread ou du fil principal et aucun faux succès. Refus de toutes requêtes avant transport, gardes laissées actives jusqu'à la fin du processus. Le [contrôle du journal entier](diagnostic_log_check.py) blob b4ebf668d3ee95e4481b2c87168dff973264e761 rejette notamment des appels tardifs après marqueur, exceptions inattendues et marqueurs doublés. Le diagnostic ne prouve pas /props, qui nécessite le serveur réel.

Tests effectivement exécutés dans le bac à sable local du relais, sans commande ARM/Mac :
- python -I -B test_diagnostic_tail.py : 18 scénarios / 18 attentes, exit0, 0.041 s, dépendances Hermes et HTTP simulées, threads Python réels, zéro transport observé dans le double. [Test](test_diagnostic_tail.py) blob c4b55ea5b7db40afa8139255428a3fbc6dc4929a ; [journal](test-diagnostic-tail.log) blob eff022369ef1ae7aa48194223366257513333c0c.
- python -B test_diagnostic_log_check.py : 15 scénarios / 15 attentes, exit0, 0.001 s. [Test](test_diagnostic_log_check.py) blob b9ab9e1d68a50d0141e9eb57d4daaef0439cc918 ; [journal](test-diagnostic-log-check.log) blob c30c1f8a0104985fb4629bfbdcb1a3ad8333b4f7.
- Fragment de diagnostic compilé localement, empreinte SHA256 8e64e3a5b028de3732df87e7cd6bb8a6174bc73b9d6a2b378f296273c9255d45 ; fonction journal effectivement importée et exécutée par le test. Les six blobs de fragments/tests/logs correspondent aux Git blob SHA calculés sur les fichiers locaux. Variante complète assemblée par remplacement exact des ancres source, non exécutée sur Hermes réel ; compilation intégrale non encore attestée. Aucun résultat de recette ni indépendance QA inventés.

DECISION : réutiliser cette variante seulement après réconciliation d'un éventuel résultat ancien fil ou acquisition d'une réservation exclusive admissible. Si ancien candidat est déjà terminal, privilégier la preuve brute existante et son contrôle intégral sans rejeu inutile. Sinon vérifier la compilation intégrale, exécuter diagnostic hors modèle sous garde originale puis reprendre C2 intacte. Aucune activation, coût, permission ou accès à un projet réel modifié. Main/ETAT inchangés par le relais ; branch isolée non promue. BLOCK_REAL_M02 et INT non démontrés.
