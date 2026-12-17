# M05 + R07 : interactions de la vue R3 et remise du renderer

**17 décembre 2026 · DEV hors ligne · pas de rendu natif.** Les trois modules R3, vue TSX comprise, passent un essai d'interaction avec des doubles. Les entrées de construction sélectionnées ont aussi été alignées et compilées **en syntaxe seule**. Le blocage restant n'est pas le téléphone : il manque un renderer exact remis par une voie admise, ainsi que l'environnement de recette natif.

## 1. La vue exacte produit les états attendus

Le [lot précédent](https://github.com/fahimahmedb/JARVIS/blob/92c4946ddd35377a5cd9a80efd24f0ff087d9c64/evidence/dot/m05-render-20261217/RECEIPT.md) exécutait le lecteur et ses fonctions d'état, pas la vue elle-même. Cette fois, la [vue R3 sélectionnée](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch) a été compilée et exécutée avec son vrai lecteur et son vrai parseur. Trois fichiers complets extraits et vérifiés par blob : core `b98e569f635597d8f5cf5a63660de4f85ee58592`, résumé `920e255b6fe025a6c6880050775bdf6d9957e330`, vue `2db8a0ebb6fe8040cc662cf380ca320f43b5fa4c`. Le compilateur Babel est celui du paquet **Node** Playwright 1.62.1 installé, SHA-256 `01511e45db7646e2a12890de8d7866caa0754c8799db6407a6345236f4bed0c4` ; il ne fournit pas un navigateur. Les hooks, le bouton, la racine, les événements et les réponses sont des doubles explicites. Les assertions portent sur l'arbre d'éléments produit, pas sur React/DOM ni sur les interactions réelles d'un navigateur.

| Interaction vérifiée | Résultat dans le témoin |
|---|---|
| Ouvrir la preuve brute | Décodage exact, libellé et `aria-expanded` changent ; convention Unicode et intervalle d'octets visibles. Le littéral de balisage reste une chaîne dans l'arbre, pas un élément ajouté. |
| Page masquée, puis événements non corrélés | La preuve disparaît ; focus, retour en ligne et notification de visibilité ne réactivent pas la page. Après `pageshow`, une seule lecture pour une rafale de signaux. |
| Fenêtre sans focus | Le réseau disponible ne relance rien avant le retour du focus. |
| Retour en ligne suivi d'un refus 403 | « En ligne » reste décrit comme indication locale ; la source est déclarée indisponible. |
| Champ non reconnu | À chacun des trois niveaux (projection, recherche, extrait), synthèse conservée mais aucun détail brut ni valeur étrangère affichés. |
| Refus 401 | État session non valide et lien de connexion déclarés ; aucun corps de refus lu. |
| Geste de déconnexion pendant une lecture | Le gestionnaire masque immédiatement la preuve, annule la lecture, puis ignore focus, retour en ligne, affichage de page et actualisation. Le formulaire de déconnexion est vérifié dans l'arbre, **pas envoyé**. |

Sur le nouveau cas Unicode, le résultat est ligne 2, colonne 11 en points de code, intervalle UTF-8 [20, 63), page 0. Une largeur d'écran ou un retour visuel ne modifie pas ces coordonnées. Dix **GET simulés**, sept corps lus, zéro requête réelle ; aucun gestionnaire ni minuteur restant à la fin. Aucune preuve d'authentification, de révocation serveur, de STOP ou de résultat métier.

[Fixture](component-fixture.json) · [témoin](component-witness.mjs) · [stdout exact](component-terminal.json). Node v24.24.0, exit 0. Script SHA-256 `5b989d13b5105657c06f876aa41047420e7799b527e50e2c7d4750812b0c4f89`.

## 2. Le prochain assemblage a des identités déterministes

Le [plan de transition existant](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/PIN_TRANSITION.json) ne livrait pas les empreintes des dépendances après alignement. La [répétition de composition](package-rehearsal.py) relit les objets d'origine exacts, aligne en mémoire l'overlay embarqué et les trois postimages sélectionnées, fait concorder les **16 empreintes** du préparateur, du contrôle terminal et du builder et calcule les identités avant tout essai de build. Elle n'écrit ni ne lance aucun de ces outils. Six sections de patch sur neuf sont inchangées ; trois, toutes nouvelles dans l'overlay, sont sélectionnées. Le fichier fixture exact garde notamment son absence de LF final.

| Objet hypothétique, **non publié et non lancé** | Git blob calculé |
|---|---|
| Préparateur embarqué | `273c8bfed9caddab53b7a2aa6451e17a94440a14` |
| Writer | `8cf7fe436d30bd47c41154b3ca538b21a90a71ab` |
| Runner de staging | `461ecb9799261b6ec2e59f85a2e62193f9e1f71d` |
| Builder | `fcf919862eb168f67a298c450264b6027c324e79` |
| Runner de build | `8eb07a1121cc54d69e3e940e343f0bf6e399711c` |

Neuf unités Python originales ou calculées compilent en syntaxe seule (CPython 3.12.16, exit 0). L'essai vérifie les bornes existantes inchangées, les différences limitées aux lignes de composition attendues et les **11 titres exacts** de vérification native sans les exécuter. L'inventaire attendu est **6 754 fichiers, 81 681 188 octets**, soit +1 239 octets par rapport au calcul précédent ; le stock réel n'a pas été mesuré. Les résultats sont dans [le terminal de composition](package-terminal.json) (fins de ligne du terminal ramenées à LF), SHA-256 `bf25b5633d461d757a8581e2e70de5e7ff214b320e03824b01f516a61560cff3`. Aucun code exécutable de préparation ou de build n'est publié ici.

## 3. Ce que la PR historique contient, et ce qui manque vraiment

L'[archive PR27](https://github.com/fahimahmedb/JARVIS/blob/8c308fb9a99702019d884c518232641af0e45fe1/evidence/lot-09/m05-relay-portable-renderer-latency-20261213/M05_NATIVE_RENDERER_PROOFS.tar.gz.b64) a été vérifiée octet par octet contre son blob `e16178729e544076e2c2e190e1b207705a449c2a`, décodée et listée en mémoire. Elle contient **16 pièces de preuve** : manifeste historique de 1 218 fichiers, reçu `hermes-build.json`, journaux, attestations et garde de lecture. Elle ne contient ni `index.html`, ni répertoire d'assets, ni JS/CSS du renderer. Le reçu du [build historique](https://github.com/fahimahmedb/JARVIS/blob/8c308fb9a99702019d884c518232641af0e45fe1/evidence/lot-09/m05-relay-portable-renderer-latency-20261213/BUILD_RECEIPT.md) ne permet donc pas de reconstruire ni d'exécuter le paquet. Le dépôt ne présentait ni run ni artifact Actions, ni release sur les lectures de cette session ; cela ne dit rien sur le stock privé hors GitHub. Pas de demande d'accès à ce stock et aucun refus contourné.

**Prochaine frontière précise :** faire remettre dans le scratch admis le paquet renderer réellement produit pour la version sélectionnée, sa fixture et leurs reçus exacts ; comparer l'identité de version, l'inventaire et l'empreinte native selon la [garde de réception](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/tools/m05_renderer_preflight.mjs). Si le paquet n'existe pas, faire relire la composition calculée ici par une autre personne/un autre rôle et utiliser seulement une voie de build distinctement admise de l'assemblage exact et du stock validé. Ne jamais substituer le vieux build à la vue R3. Ensuite seulement : exécuter les 11 scénarios natifs sous leurs garanties d'origine ; WebKit/Safari et l'appareil se vérifient séparément. Toujours bloqués ici : paquet réel, environnement WebKit, auth effective, C01/C10 complets. Le geste sur iPhone se réserve à la recette privée (lisibilité, gestes, reconnexion, corrélation des reçus), pas aux calculs de sources.

## Reproduire sans construire

Vérifier [les empreintes](SHA256SUMS) et utiliser des copies exactes des entrées déjà admises. L'exécution du composant a lu `patch` et `fixtureRaw` via stdin ; la répétition de composition a reçu les cinq chaînes UTF-8 via stdin et ne les a pas écrites. Pour une reproduction depuis des copies locales exactes :

```sh
sha256sum -c SHA256SUMS
node component-witness.mjs "$OVERLAY_R3" component-fixture.json
python3 -ISB package-rehearsal.py "$WRITER_HISTORIQUE" "$BUILDER_HISTORIQUE" \
  "$OVERLAY_R3" "$TRANSITION_R3" "$ARCHIVE_PREUVES_PR27"
```

Entrées : [writer historique](https://github.com/fahimahmedb/JARVIS/blob/c604582c2da0775ef9ae162db14d9c618f748bd8/evidence/lot-09/m05-r3-composed-candidate-relay-20261216/m05-stage-native-tmpfs.py), [builder historique](https://github.com/fahimahmedb/JARVIS/blob/c604582c2da0775ef9ae162db14d9c618f748bd8/evidence/lot-09/m05-r3-composed-candidate-relay-20261216/m05-build-native-tmpfs-r3.py), [overlay sélectionné](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch), [transition](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/PIN_TRANSITION.json), [archive de preuve](https://github.com/fahimahmedb/JARVIS/blob/8c308fb9a99702019d884c518232641af0e45fe1/evidence/lot-09/m05-relay-portable-renderer-latency-20261213/M05_NATIVE_RENDERER_PROOFS.tar.gz.b64). Aucun produit, droit, téléphone, service, PR ou `main` modifié.
