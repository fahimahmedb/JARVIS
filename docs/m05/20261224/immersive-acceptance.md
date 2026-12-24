# M05 · Mode JARVIS immersif natif : conception, recette et enrichissements
**Statut : proposition de conception à valider.** Aucun build iOS, aucune permission réelle, aucun enregistrement, aucune synthèse audio, aucun appel d'inférence, aucun déploiement. Les composants vocaux ne sont pas qualifiés. Le modèle texte candidat ne vaut pas autorisation de service vocal.

## Parcours décidé à spécifier
Conserver les quatre entrées Accueil (Conversations, Projets, Atelier, Profil et Réglages). Ajouter un **raccourci distinct** JARVIS, plein écran volontaire, également accessible au menu global et depuis une conversation autorisée. Une entrée immersive n'est ni un nouveau projet, ni un nouveau fil, ni une nouvelle file de travail. Elle reprend le contexte autorisé, ou propose de choisir le contexte. Mic désactivé à l'entrée. L'écran peut passer de l'écoute à la réponse vocale et revenir au texte sans changer d'identité conversationnelle. Retour au premier plan : vérifier droits et état du même tour avant de réafficher; redémarrage complet : Accueil, jamais écoute automatique.

La matrice historique 44 SFD, 184 écrans/états, 769 transitions et 628 exigences demeure intacte. Delta explicite : S44–S51 (8), OWNER:IMMERSIVE:01–10 (10), V00–V15 (16) et IMT001–IMT066 (66). 13 anciens états réutilisés. Si accepté, ensemble proposé 52 SFD, 200 états, 835 transitions, 638 exigences, **sans prétendre que l'extension est implémentée**. Trois règles de sécurité globales précédentes à toutes les transitions, non comptées comme copies de gestes. Les 4 contrats voix sont des projections logiques, pas des routes HTTP nouvelles.

## Interface immersive
- Prêt : anneau calme, micro OFF, parole et texte; indication de contexte visible et aide à la correction d'une transcription.
- Écoute : feedback de capture réellement active, terminateur et annulation visibles. Pas de réaction décorative à un micro éteint.
- Transcription : état distinct, brouillon modifiable local, envoyer explicitement. Pas de nouvel envoi pendant la transcription.
- Travail : état et âge de la preuve, file ou traitement réellement observé, pas de pourcentage fictif ni chaîne de pensée. Inconnu reste inconnu; possibilité de quitter l'immersion sans arrêter le travail admis.
- Parole : lire la réponse originale vérifiée et permettre d'interrompre, reprendre uniquement le même résultat, ou consulter le texte et ses sources. Arrêter la parole n'est pas STOP. **STOP global** explicitement nommé et confirmé; ne pas présenter « arrêter cette mission » comme opération établie sans route dédiée et autorisée.
- Hors ligne : expliquer le blocage, laisser ouvrir un brouillon neutre non lié si nécessaire; aucune file locale cachée, aucun rejeu, pas de contenu privé si droit périmé.
- Deux modes: tap/maintien volontaire avec confirmation de tour initiale; futur dialogue mains libres et interruption orale seulement par consentement de session distinct, tests d'écho et preuve de fonctionnement. Ne pas assimiler cette proposition à un appel bidirectionnel simultané déjà opérationnel.
- Animation statique alternative quand Réduire les animations, fallback texte toujours présent. Aucune palette gagnante imposée, aucun mimétisme d'autres assistants. Cendre/Pierre/Ardoise à comparer dans charte existante.

## Choix techniques étudiés, sans installation ni sélection d'un package
Priorité **SwiftUI natif** plutôt qu'une dépendance animée complexe. L'interface a peu d'états et n'a besoin ni d'asset lourd, ni de shader 3D, ni de moteur graphique externe.
| Choix | Valeur | Condition et risques |
|---|---|---|
| SwiftUI PhaseAnimator / KeyframeAnimator / TimelineView | animation sobre déclenchée par événements et performances maîtrisables | limiter boucle et fréquence active ; Respect de Réduire les animations ; arrêter à l'arrière-plan ; revalider SDK/appareil cible |
| Speech (SFSpeechRecognizer + SFSpeechRecognitionRequest), AVAudioEngine | transcription de parole, ressources système | autorisations micro et Speech distinctes ; vérifier supportsOnDeviceRecognition **et** requiresOnDeviceRecognition ; si l'appareil/langue ne permet pas local, texte uniquement par défaut ; jamais Speech réseau implicitement |
| AVSpeechSynthesizer, delegate, AVAudioSession | lecture d'une réponse originale, contrôle d'état/interruptions | confirmer voix disponible et opération hors ligne sur iPhone cible ; gestion d'interruptions et changements de sortie ; sans voix personnelle ni export audio persistant ; pas TTS distant sans autorisation prix/destination séparée |
| Accessibilité SwiftUI | lecture VoiceOver, Dynamic Type, commandes 44pt+, réduire le mouvement | noms et état vocal explicites; ne jamais coder état uniquement couleur/animation |
Ces APIs sont des fonctionnalités du SDK, pas des offres API payantes par appel. Ne pas confondre ce point avec la disponibilité d'une voix/langue sur l'appareil, frais de distribution, téléchargement de voix ou signature déjà prouvés : **inconnus à tester**. Aucun nouveau coût engagé. Documentation primaire consultée :
- [supportsOnDeviceRecognition](https://developer.apple.com/documentation/speech/sfspeechrecognizer/supportsondevicerecognition) ; [requiresOnDeviceRecognition](https://developer.apple.com/documentation/speech/sfspeechrecognitionrequest/requiresondevicerecognition).
- [Autorisation Speech](https://developer.apple.com/documentation/speech/asking-permission-to-use-speech-recognition) ; [Tutoriel transcrire](https://developer.apple.com/tutorials/app-dev-training/transcribing-speech-to-text).
- [Session audio](https://developer.apple.com/documentation/avfaudio/avaudiosession) ; [Synthétiseur vocal](https://developer.apple.com/documentation/avfaudio/avspeechsynthesizer) ; [delegate](https://developer.apple.com/documentation/avfaudio/avspeechsynthesizerdelegate).
- [Animations](https://developer.apple.com/documentation/swiftui/animations) ; [PhaseAnimator](https://developer.apple.com/documentation/swiftui/phaseanimator) ; [Réduire les animations](https://developer.apple.com/documentation/swiftui/environmentvalues/accessibilityreducemotion).
La documentation de Speech indique le traitement serveur possible par défaut : le contrôle explicite du mode local est bloquant, non cosmétique. Éviter la saisie et la capture de données privées avant revalidation.

## Recette physique, future après accord conception et autorisation
Toutes les preuves utilisent un corpus fictif, horodatage monotone par phase, compte de tentatives, reçu et digest plutôt que contenu privé dans journaux. Le réseau privé et l'iPhone physique avec version/architecture réelles doivent être qualifiés séparément. Ne pas donner un résultat de vraie recette à partir d'une maquette.
| ID | Parcours | Oracle de recette / seuil critique |
|---|---|---|
| VO-R01 | Home → immersion → fermer → relancer | 4 tuiles non régressées; zéro capture avant geste; relance à Home; zéro admission d'ouverture |
| VO-R02 | Fil existant → immersion → permission refusée | texte utilisable dans même contexte autorisé; zéro mic/POST, pas relance sans volonté |
| VO-R03 | Permission accordée → écoute → annuler | indicateur mic réel; cesse capture, buffer purgé; zéro admission |
| VO-R04 | Speech local non supporté dans langue choisie | zéro transmission audio externe; texte accessible, erreur distincte |
| VO-R05 | Dictée fictive erronée → édition → confirmer | exact texte corrigé; cid/tid/after/engine et scope exacts, un seul envoi, une seule admission |
| VO-R06 | Double appui et ACK perdu | le premier identifiant seul existe; UNKNOWN + readback; zéro double POST automatique |
| VO-R07 | Moteur fort absent / prix inconnu / cap atteint | admission refusée, cause visible, aucun fallback moteur léger ni coût; disponibilité voix locale distincte |
| VO-R08 | Attente file → traitement → réponse | aucun faux progrès; reçu original, label de fraîcheur; aucune lecture d'effet inconnu |
| VO-R09 | Réponse vérifiée → Lire → interrompre → reprendre | même digest/reçu, position connue ou début, zéro nouvelle inférence; aucun STOP mission |
| VO-R10 | Nouvelle question volontaire pendant lecture | playback OFF avant capture; mic consentement visible; nouvelle admission seulement après confirmer |
| VO-R11 | App passe arrière-plan / appel / verrouillage | cessation capture/lecture; pas de capture de fond; aucune relance automatique; retour A08 revalidé |
| VO-R12 | Couper connexion avant/après ACK et revenir | aucun envoi à l'aveugle; distinction UNKNOWN/REFUSED; vérifier même tid; pas de faux STOP |
| VO-R13 | Retirer accès pendant prêt/écoute/brouillon/attente/réponse/lecture | priorité universelle; aucun contenu périmé ni lecture/capture après retrait |
| VO-R14 | STOP global depuis attente | confirmation portée globale; révocation selon contrat; quiescence séparée; aucun STOP ciblé fictif |
| VO-R15 | Mac/IPhone — autre appareil lit réponse | même demande, reçu, citations, une seule tentative; pas recomposition ; pas audio enregistré transmis |
| VO-R16 | Route Bluetooth/écouteurs/haut-parleur change | interruption réelle, retour explicite; ne pas activer mic automatiquement |
| VO-R17 | VoiceOver/Dynamic Type/réduire mouvement, contraste, texte intégral | toutes actions accessibles sans animation/son; cibles ≥44pt, pas chevauchement ni piège navigation |
| VO-R18 | Retirer permission, langue indisponible, bruit, terme spécialisé finance, fr/darija | mesurer WER, correction, abandons; aucune garantie de reconnaissance darija avant essai réel |
| VO-R19 | Confidentialité: inspection sandbox, traces, requêtes réseau et budgets | audio/transcription annulée non persistée; pas de clé fournisseur, zéro envoi non admis; montant réel distinct des tarifs, pas d'inférence pendant lecture |
| VO-R20 | Endurance et batterie sur session bornée | mesurer devis/consommation framerate/énergie/température/mémoire, p50 p95 capture→transcript→admission→réponse→son; pas de chiffres inventés; critères geler avant essai physique |
Refus d'admission, retour lecture et synthèse locale ont des contrats distincts. Aucune mission externe ne doit être rejouée pour recréer un résultat.

## Fonctions complémentaires à haute valeur (hors delta obligatoire)
1. **Retour au même tour** depuis immersion/notification/Atelier (si signal autorisé), lire reçu au lieu de renvoyer; pas de push ni service de notification nouveau présumé. Priorité P1 ; réutiliser reprise SFD existante.
2. **Navigation « ouvrir ce projet / ouvrir la dernière décision »** via intention locale structurée après transcription, sélection explicite du scope et confirmation des effets; ne pas déduire une permission d'une phrase. P2.
3. **Mode lecture seule rapide** du dernier résultat vérifié sans nouveau modèle, sur texte/voix admise; confidentialité et droit à chaque affichage, évite un calcul inutile. P1.
4. **Raccourcis système** App Intents/Home Screen Widget pour ouverture au contexte neutre seulement, pas écoute en tâche de fond, ni information de projet sur écran verrouillé, ni admission automatique. P3, après validation SFD et sécurité.
5. **Commandes contextuelles accessibles** (arrêter lecture, répéter, texte, fermer, demander correction) ; hors-ligne conserve possibilité de quitter/texte neutre. Gestes Siri/Shortcuts distincts et non substituts de droits; P2.
Ces idées n'ajoutent pas de nouvelles SFD historiques ni ne sont comptées comme livraison : choix à arbitrer après les maquettes, sans développement de production.

## Interface native : phases réellement exposables par la couche candidate
Le candidat de composition /chat fournit désormais la projection `engine` pour demande forte avec `requested, route, state, reason, fallback=false, phase, effect_ordinal, effect_state, progress_percent=null, thinking=null`. Ce sont des phases en lecture du travail, **pas** des métriques d'avancement ni une preuve de liveness. Le client ne appelle pas le fournisseur pour les lire.
| Phase source | Présentation M05 | État présentation |
|---|---|---|
| QUEUED | En file (observé) | V07 |
| WAITING_ROUTE | En attente de route (voir raison et état d'admission) | V07, ou V13 si indisponibilité confirmée |
| PREPARING | Préparation observée | V07 |
| CHECKING_ROUTE | Vérifie la route autorisée | V07 |
| RESERVED | Capacité réservée pour tentative, non preuve de débit ou facturation | V07 |
| PROVIDER_PENDING | Réponse du moteur attendue, état SENT observé | V07 |
| CHECKING_RESPONSE | Contrôle réponse/usage reçus | V07 |
| VERIFYING_OR_ARCHIVING | Validation/archivage en cours | V07 |
| RECEIPT_READY | Résultat et reçu originaux à vérifier sous droit | V08 seulement si original vérifié; sinon C21 |
| STOPPED | Arrêt déclaré, quiescence séparée | C22 |
| UNKNOWN ou INTERRUPTED | État/effet non confirmé, aucun rejeu | C19/C21 selon preuve, jamais V08 ni V09 |
En cas de phase non reconnue, dégrader à « état non confirmé », masquer ébauche de réponse, ne pas fabriquer de progression. Toute phase périmée devient « dernière observation »/indisponibilité. Une lecture du résultat ne déclenche jamais une requête moteur supplémentaire.

Contrat vocal de métadonnées M01 distinct : `VOICE_READY`→V02, `TEXT_READY`→V12, `LISTENING`→V04, `TRANSCRIBING`→V05, `TURN_READY`→V06, `WAITING_NATIVE`→V07, `PLAYBACK_READY`→V08, `SPEAKING`→V09, `DEGRADED`→V13, `CLOSED`→V00/V14 et `STOPPED`→C22/accès retiré selon nature preuve. `WAITING_CANCEL` n'atteste aucune annulation distante. Le contrat proposé exige geste explicite et digest exact du texte édité; le serveur natif demeure seul autorisant admission et déduplication. 
**Points à verrouiller en intégration** : fermer la surface (ou background) pendant WAITING_NATIVE ne doit pas produire de cancel/STOP; même tour continue en file. Lecture située à V08 ne doit pas démarrer une synthèse automatiquement sans geste Lire ou consentement de session explicite. Tant ces points ne sont pas prouvés en version intégrée, ne pas présenter le mode voix comme opérationnel.

## Revue open source complémentaire, sources primaires
Objectif : ne choisir une dépendance que si elle améliore un besoin réel démontré. Les licences du code ne confèrent pas les droits de reprendre les animations, voix, polices, médias ou poids de n'importe quelle origine. Le dépôt cible ne présente pas de fichier LICENSE au chemin racine consulté; aucune redistribution de code tiers n'est donc proposée sans vérification de la politique de licence du dépôt et notices requises.
| Option | Dépendance et compatibilité déclarée | Évaluation |
|---|---|---|
| SwiftUI et SDK Apple | APIs natives, pas de binaire d'un fournisseur ajouté; version SDK/appareil physique à confirmer | **Choix recommandé en conception** : anneau et phases simples, contrôle de performance, VoiceOver et mouvement réduit. Aucun nouvel achat présumé. |
| [Lottie iOS](https://github.com/airbnb/lottie-ios) [licence Apache-2.0](https://github.com/airbnb/lottie-ios/blob/master/LICENSE), [manifest](https://github.com/airbnb/lottie-ios/blob/master/Package.swift) | branche master observée iOS ≥15.0, Swift tools 6.0; package.json 4.6.1, dépendance airbnb/swift 1.2+, manifeste privacy; [releases](https://github.com/airbnb/lottie-ios/releases) en maintenance | Alternative si storyboard vectoriel réellement complexe; uniquement assets originaux embarqués et version verrouillée. Pas de JSON arbitraire distant; bench performance/VoiceOver; notices, dépendances et corrections de sécurité à vérifier. Pas utile pour l'anneau initial. |
| [Rive iOS](https://github.com/rive-app/rive-ios) [MIT](https://github.com/rive-app/rive-ios/blob/main/LICENSE), [manifest](https://github.com/rive-app/rive-ios/blob/main/Package.swift) | branche main : iOS ≥14.0, Swift tools 5.10, binaire XCFramework 6.32.1; [releases](https://github.com/rive-app/rive-ios/releases) montrent maintenance | Runtime permis par licence, mais binaire et outils/exports/actifs distincts, éventuels services commerciaux non requis ni autorisés. État de script/artboard externe = risque; n'introduire ni téléchargement ni exécution d'animation externe. Non retenu en V1. |
| [whisper.cpp v1.9.6](https://github.com/ggml-org/whisper.cpp/tree/v1.9.6), [licence MIT](https://github.com/ggml-org/whisper.cpp/blob/master/LICENSE), [modèle Whisper MIT](https://github.com/openai/whisper/blob/main/LICENSE) | iOS annoncé; base multilingue poids 142 MiB RAM indicative ~388 MB, small 466 MiB ~852 MB selon amont. [Modèles](https://github.com/ggml-org/whisper.cpp/tree/v1.9.6/models) | Alternative STT locale si Speech ne fonctionne pas localement. Pas de modèle téléchargé, bundle compilé, licence de dérivé ou WER/timing/batterie attestés. Tester appareil réel français/darija, offline, RTF/mémoire/qualité, et vérifier hash/poids/conditions tierces. ASR seulement, pas TTS. |
| Sherpa-ONNX | agrégat possibles licences transitive modèles et phonémisation | Non retenu : preuve binaire et licence modèle/phonémisation manquante. Préférer voix système qualifiée ou texte. |
Les tailles et versions proviennent des manifestes/docs amont observés; la compatibilité déclarée ne qualifie pas l'installation ou l'architecture réelle. Aucun SDK, package, modèle, asset ni audio téléchargé ou exécuté. Si un composant est retenu après recette, produire SBOM, verrou de versions+SHA, notices, vérification vulnérabilité/licence/privacy et acceptation propriétaire, puis build séparément autorisé.

**Correction du contrat candidat M01 confirmée (métadonnées uniquement)** : l'interruption locale n'émet plus de demande d'annulation; fermeture en exécution admise → DETACHED, lecture ultérieure sous droits, mission continuée; cancel ciblé séparé, geste exact et autorisation qualifiée absente par défaut. Réception vérifiée → PLAYBACK_READY_ONLY, préparation TTS seulement après demande ou préférence de session explicite, SPEAKING seulement sur événement réel. DETACHED correspond à V11/V14, PLAYBACK_PREPARING est un état local d'attente dans V08, non V09. Contrôle séparé des tests de métadonnées M01 : 20/20. Cela ne qualifie ni la synthèse, ni la capture, ni la synchronisation physiquement sur iPhone.
