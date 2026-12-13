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
