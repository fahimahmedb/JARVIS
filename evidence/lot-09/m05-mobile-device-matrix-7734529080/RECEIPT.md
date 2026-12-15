# M05 — Delta matrice de recette mobile, 15 décembre 2026

PASS_SCOPE_M05_MATRIX_METADATA_ONLY / READY_PREPARATION_ONLY / BLOCK_MOBILE_ENVIRONMENT_ADMISSION. OWNER #7734431696, claim #7734529080. Priorité haute iPhone 14 Pro Max. Extension du reçu [M05 mobile preparation](../m05-mobile-preparation-7733599883/RECEIPT.md) 078da8b73167c9077d736f9c0d34f43bcc1e271d, pas nouveau système de recette. Base e237e7d52df435dd17a101eaf55df0f2ba95480e; les deux témoins et les 30 méthodes existantes ne sont ni modifiés ni rejoués. Contrat M05 b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d R09/C10 inchangés. Nouveau choix OWNER #7734567730 : Linux WebKit admis d'abord, puis simulateur Safari iOS admis; workflow candidat non déclenché seulement si quota/permission inconnus.

## Matrice proposée (réemploi des profils existants)

Dimensions d'écran logiques nominales en portrait à l'échelle native, distinctes des pixels physiques et du viewport navigateur. Les deux colonnes de viewport ci-dessous sont **des valeurs de descripteur**, pas des mesures dans un navigateur. Priorité et profils de recette explicités, sans seuil nouveau.

| Classe / modèle | Écran physique px P | Écran logique P | Preset P | Preset L | DPR preset | Priorité |
|---|---:|---:|---:|---:|---:|---|
| Petit / iPhone SE (preset ancien, 1re génération) | 640×1136 | 320×568 | 320×568 | 568×320 | 2 | Garde petit écran |
| Standard / iPhone 13 | 1170×2532 | 390×844 | 390×664 | 750×342 | 3 | Régression existante |
| Standard / iPhone 14 | 1170×2532 | 390×844 | 390×664 | 750×340 | 3 | Variante standard |
| Pro / iPhone 14 Pro | 1179×2556 | 393×852 | 393×660 | 734×343 | 3 | Haute |
| Grand / iPhone 14 Pro Max | 1290×2796 | 430×932 | 430×740 | 814×380 | 3 | **Premier smoke test, priorité haute OWNER** |
| Très grand / iPhone 16 Pro Max | 1320×2868 | 440×956 | ABSENT | ABSENT | — | Couverture à préparer |
| Comparaison / iPhone 15 | 1179×2556 (nominal, calcul) | 393×852 | 393×659 | 734×343 | 3 | Alias potentiel de classe uniquement |
| Comparaison / iPhone 15 Pro | 1179×2556 (nominal, calcul) | 393×852 | 393×659 | 734×343 | 3 | Alias potentiel de preset uniquement |
| Comparaison / iPhone 15 Pro Max | 1290×2796 | 430×932 | 430×739 | 814×380 | 3 | Comparaison de classe |

Sources Apple pour les pixels et écrans des classes principales : [SE](https://support.apple.com/en-us/112005), [13](https://support.apple.com/en-au/111872), [14](https://support.apple.com/en-us/111850), [14 Pro](https://support.apple.com/en-za/111849), [14 Pro Max](https://support.apple.com/en-us/111846), [16 Pro Max](https://support.apple.com/en-ie/121032), [15 Pro Max](https://support.apple.com/en-us/111828). Native scale arithmetic 6/6 ci-dessous; point nominal n'est pas une mesure CSS sur Safari. Registre Playwright 1.57.0 package local, 54125 B, SHA256 fb50035fba65f5470a2e4776e54043a27625e73831eb3bb9e758bb2887e348bd; lecture JSON passive. Tous les 16 descripteurs présents ont isMobile/hasTouch=true, defaultBrowserType=webkit. Le champ screen est absent pour SE, reste déclaré portrait dans les descripteurs landscape des autres modèles : ne pas le substituer aux valeurs réellement observées. Les chaînes UA déclarées ne prouvent pas OS ou moteur exécuté.

**Déduplication :** 13/14 ont des hauteurs paysage différentes (342/340), 14 Pro/15 des hauteurs portrait différentes (660/659), 14 Pro Max/15 Pro Max 740/739 ; leurs UA diffèrent. 15 et 15 Pro ont les mêmes données de descripteur aux deux orientations dans ce registre, pas une preuve d'équivalence iOS. Conserver chaque modèle exigé ; ne dédupliquer une répétition de pur layout que si toutes dimensions pertinentes, mode, configuration, moteur/build/version, safe areas et états sont effectivement équivalents et documentés. Aucune déduplication de recette Safari physique par taille. 16 Pro Max absent du registre installé dans les deux orientations ; si seul un rectangle 440×956 / 956×440 est disponible dans un environnement admis, le marquer SYNTHETIC_FULL_SCREEN_GEOMETRY_ONLY, pas émulation exacte ni valeur attendue de viewport Safari ; viewport réel UNKNOWN tant que non mesuré.

## Exécution future dans le parcours existant

Réutiliser les huit titres natifs (suite 37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2), l'observateur géométrique 5560bb2e4b9be30c7ef9eafb58607bdc9a313f2e et lifecycle ef4d3e1298ea7708e3868cbf53d914a111bd3b4a. Ne pas relancer leurs tests Node. Leurs marqueurs ne donnent aucune autorité. Couverture des états, avant/après, captures uniquement synthétiques sans secrets et sans données de projet. Pas de nouveau seuil produit, aucune prétention de PASS sur une dimension seule.

- Première tranche : 14 Pro Max portrait et paysage, puis 14 Pro et autres classes; smoke de consultation fermée sur artefact exact et admis, ouverture/fermeture du détail local, défiler jusqu'à sa fin, relecture après rotation (deux sens paysage lorsque supportés). Mesurer séparément layout et visualViewport, largeur/hauteur, offsets/scale/DPR, dimensions écran observées et mode; si absents UNKNOWN. Le témoin existant retourne innerWidth/innerHeight/DPR/visualViewport, géométrie document/main/contrôles et comptes, pas screen réel, safe-area numérique ni screenshot; compléter manuellement dans la recette existante, sans nouveau témoin.
- Dynamic Island/encoche et indicateur bas : inspecter les quatre bords en portrait et paysage, barres visibles puis réduites après défilement, retour à l'état initial. Relever les insets de styles existants si mesurables sans modification; si non mesurables, noter UNKNOWN et observation visuelle séparée; ne pas déduire zéro d'un champ absent. Vérifier qu'une commande ou preuve ne se retrouve pas masquée (vue en lecture seule, pas de commande réelle).
- Clavier : seulement sur un champ existant dans une surface synthétique admise (login de fixture si pertinent); aucun champ, secret, saisie de commande ou nouvelle route à créer. Avant/après focus, clavier affiché puis fermé, constater visualViewport/offsets et accessibilité des contrôles; si la consultation fermée n'a pas de champ, ne pas prétendre avoir testé le clavier dans cette vue. Marquer NON_EXECUTED ou non applicable à ce seul écran avec raison; conserver le scénario de recette authentification applicable.
- Débordement : distinguer document/main et bloc preuve; comparer scrollWidth/clientWidth, défilement vertical attendu et horizontal inattendu, lisibilité de l'empreinte/texte et preuve brute sur petit et grand écran. Un élément compté avec rectangle nul n'est pas visible. Vérifier capture et interaction réelle; aria-expanded seul n'est pas preuve d'un geste réussi.
- Tactile : observations des dimensions et de l'espacement des contrôles existants Actualiser, Se déconnecter, Afficher/Masquer (sans effet métier); vérifier qu'ils sont accessibles sans action involontaire dans le scope admis. La recommandation Apple de 44×44 pt est un repère de conception, pas nouveau seuil gelé ni équivalence CSS/points garantie. [Apple accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility?trk=public_post_comment-text).
- Rattacher chaque observation à l'identité de session/contexte de recette, modèle ou profil exact, OS/engine/version, orientation, mode de navigateur, artefact et reçu. Ne pas joindre deux contextes par séquence, viewport ou horloge seuls. Distinguer DOM WebKit, simulateur Safari iOS et appareil physique; barres, clavier, vrai toucher, réseau, verrouillage et validation OWNER exigent leur propre preuve. Aucun STOP/commande/rejeu d'essais 01/02.

Références : [Playwright emulation](https://playwright.dev/docs/emulation), [WebKit safe areas](https://webkit.org/blog/7929/designing-websites-for-iphone-x/), [VisualViewport](https://developer.mozilla.org/en-US/docs/Web/API/VisualViewport), [Apple layout](https://developer.apple.com/design/human-interface-guidelines/layout). Pas d'installation ni navigateur.

## Vérification réellement exécutée

Linux Chat Python3.13.5 PID415, python -I -B check.py exit0 et outil succès. Reproducteur [check.py](check.py), blob 655aa7f67eef1c87a6db2ff6bb941d2667f16439, SHA256 340c71dd5b957e2350a0fac52e8f3986bd7c685cd60c918f727931edb0fa5294; GET distant exact confirmé. Scratch propre supprimé. Journal :

```
REGISTRY_PIN PASS bytes=54125 sha256=fb50035fba65f5470a2e4776e54043a27625e73831eb3bb9e758bb2887e348bd
PRESET_FIELDS 16/16; MISSING_EXACT_16_PRO_MAX 2/2 (absence in this registry only)
PHYSICAL_NATIVE_SCALE_ARITHMETIC 6/6
PASS 13/14 same screen but different landscape
PASS 14 Pro/15 same screen but different portrait
PASS 14 Pro Max/15 Pro Max same screen but different portrait
PASS 15/15 Pro identical descriptor data in both orientations
PASS landscape screen metadata not assumed rotated
PASS SE screen field absent, not inferred from viewport
PASS UA strings distinguish 13/14, 14 Pro/15 and 14 Pro Max/15 Pro Max
DISTINCTION_CHECKS 7/7; ENGINE_BUILD UNKNOWN; REAL_VIEWPORT NON_EXECUTED; NO_BROWSER_LAUNCHED
PASS_SCOPE_M05_MATRIX_METADATA_ONLY
PROCESS_EXIT=0
OWN_SCRATCH_REMOVED=1
```

Pas de nouvelle méthode de test produit; 16 contrôles de descripteurs, 2 absences, 6 calculs, 7 distinctions = contrôle de métadonnées uniquement. Aucun viewport effectivement observé, test natif, navigateur, simulateur, appareil physique, droit, coût ajouté, Oracle/Mac/Quant, projet réel, commande, activation, merge/main/ETAT, Work/Codex/automation. Activité ancienne UNKNOWN. BLOCK_LOCAL_BROWSER_POLICY et BLOCK_M05_BUILD_AUTHORIZED_PATH #7698321540, C01/C10 PARTIAL, F21/F22 PARK préservés. Suite : appliquer décision #7734567730, établir runner distinct autorisé/coût zéro et disponibilité artefact exact avant premier smoke réel. Matrice prête, pas capacité mobile qualifiée.
