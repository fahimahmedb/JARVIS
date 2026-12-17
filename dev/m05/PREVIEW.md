# M05 · Une commande locale pour générer les vues DEV

Plus besoin de recomposer les branches fichier par fichier. Depuis un **clone Git privé et complet** qui possède déjà les objets épinglés, exécuter :

```sh
python3 -I -S -B dev/m05/preview_offline.py
```

La commande écrit uniquement le HTML sur la sortie standard. Remplacer ou rediriger la sortie vers **un nouveau fichier** de test pour ouvrir la page hors ligne. Les exemples déjà produits restent disponibles ci-dessous : aucune commande n’est nécessaire pour les lire.

| Option `--vue` | Résultat exact du banc synthétique | Exemple ouvrable hors ligne |
|---|---|---|
| `tournee` (par défaut) | Cinq demandes, trois projets, quatre résultats locaux relus et un blocage présenté à sa place dans l’ordre réel | [Passage autonome](autonomy.html) |
| `mission` | Une projection de la comparaison, limitée à un document et à ses preuves | [Consultation d’une source](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/consultation.html) |
| `comparaison` | Quatre intervalles comparant des contenus distincts, sans compter deux fois une copie | [Comparaison](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/comparaison.html) |
| `copie` | Résultats relus après perte du dépôt et du cache de test ; aucun chiffre sur les cartes sans preuve ou sous STOP | [Lecture de copie](recovery.html) |

**Ce que fait le lanceur.** Il lit seulement les objets Git locaux identifiés dans le [manifeste](preview-pins.json), contrôle leurs empreintes, s’isole dans un répertoire temporaire, exécute la vue choisie et relit les objets avant de restituer un fichier complet. Suivant la vue, 21, 24 ou 25 fichiers sur 28 possibles. Aucun checkout, fetch, clé, npm, modèle, service, changement dans le clone d’origine ou lecture de documents réels. Un objet absent fait arrêter sans téléchargement, un manifeste modifié sans génération de page. Un ZIP sans objets Git ne suffit pas.

**[Recette effective](preview.log) :** les quatre commandes ont été exécutées dans un clone temporaire éphémère ne contenant que les 28 objets épinglés. HTML attendu pour chaque vue. Quatre refus vérifiés : pas de clone, objet local absent, manifeste altéré, lancement sans isolation. Les 49 fichiers et 28 objets du clone synthétique n’ont pas changé. Le [script de contrôle](check_preview_offline.py) utilise uniquement les mêmes exercices, sans manipuler la branche d’origine. CPython 3.12.16, SQLite 3.55.0, Git local. Les nouvelles invocations créent de nouvelles tentatives ; leurs SHA-256 de sortie ne sont pas ceux des captures figées.

**Limite.** Ce lanceur rend vérifiables les fonctions DEV déjà livrées. Il ne rend pas la lecture authentifiée sur iPhone opérationnelle. Le renderer exact et la preuve du canal privé restent nécessaires ; [composition prête, build non lancé](R3-SOURCE.md).

## Environnement de travail M05 : WebKit macOS

**Décision en vigueur.** WebKit macOS, sur le Mac existant, est suffisant pour poursuivre le développement et les régressions d’interface iPhone. On ne bloque plus ces travaux sur Xcode, le simulateur ou l’iPhone physique. Le banc utilise une `WKWebView` hors ligne à stockage non persistant, sans fenêtre et sans toucher au profil Safari. Les dimensions 393 × 852 et 430 × 932 px CSS sont les profils portrait de travail.

Depuis un clone privé qui contient les objets épinglés :

```sh
osascript -l JavaScript dev/m05/qa/webkit_macos.js
```

[Script reproductible](qa/webkit_macos.js) · [reçu du banc](qa/webkit_macos_receipt.json). Les quatre vues figées ont passé 8 rendus, 18 cycles d’ouverture et de fermeture des rubriques et deux détections d’un débordement injecté. Le script contrôle les empreintes des fichiers lus, les largeurs et la taille des zones interactives.

**Ce n’est pas une équivalence production.** Ni le tactile ni les comportements propres à Safari iOS ne sont validés, et le banc n’authentifie personne. Le paquet R3 demeure distinct. Quand le canal privé sera prêt, la recette finale minimale restera : ouvrir, dans Safari sur l’iPhone, un résultat de test transmis par JARVIS via ce canal, puis toucher une rubrique et vérifier qu’elle s’ouvre et reste lisible.

### Passer les vues fraîchement générées dans le même banc

```sh
python3 -I -S -B dev/m05/qa/webkit_generated.py
```

La commande régénère les quatre vues dans l’environnement synthétique épinglé, puis teste leurs octets actuels, pas les captures historiques. Si le clone complet est sur une autre machine, produire le JSON synthétique avec `--emit`, puis le passer sur l’entrée standard de `osascript -l JavaScript dev/m05/qa/webkit_macos.js generated-json` sur macOS. Ni le canal privé ni les fichiers réels ne sont sollicités. Il faut Python 3 et les outils Git déjà disponibles, pas Xcode complet.

[Reçu de la première recette fraîche](qa/webkit_generated_receipt.json) : 12 rendus à 320, 393 et 430 px CSS, 27 ouvertures/fermetures, aucun débordement ; 3 débordements témoins bien détectés. Un lot incomplet et un HTML modifié après génération sont refusés. Les 8 essais de référence sur captures restent verts.

## Relire une remise documentaire M03 sur la vue mobile DEV

La [nouvelle vue](m03-delivery-preview.html) accepte la remise expurgée obtenue par M03 **après disparition de l’archive fictive**. Elle ne relance ni ne relit le dossier. Elle affiche la demande et la tentative séparément du rapport, les chiffres de vérification littérale et les empreintes, sans inventer une conclusion métier, une exécution fraîche ou un statut STOP courant. Aucun accès à une file d’attente, au modèle, au disque Oracle ni au canal privé.

La vue exige une identité attendue fournie **indépendamment** du JSON entrant : demande, tentative, plan et remise. Elle vérifie les empreintes du rapport et de l’enveloppe. Ces empreintes ne remplacent ni une autorisation, ni un compte, ni une vérification serveur du STOP ; le futur canal devra faire ces contrôles à chaque accès. En cas d’écart, aucun HTML n’est produit.

Pour le jeu d’essai connu, depuis un clone privé qui possède le [reçu original de M03](https://github.com/fahimahmedb/JARVIS/blob/5f1c2e2c4a89887f8044738a18e732875d4968d8/dev/m03/fixtures/historical-readback.synthetic.json) :

```sh
git cat-file blob 5f1c2e2c4a89887f8044738a18e732875d4968d8:dev/m03/fixtures/historical-readback.synthetic.json \
  | python3 -I -S -B dev/m05/render_m03_delivery.py --request-id D04-synthetic-readback --attempt 1 \
      --plan-sha256 4872af8202d3fc1087c1aaa30dca04946c3be05a3bb7f5efb9ed88b925e362aa \
      --delivery-sha256 ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7 --webkit-json \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m03-delivery-json
```

Sans l’option `--webkit-json`, le renderer écrit la vue HTML seule. Pour reproduire les contrôles d’identité et de périmètre, passer le même reçu à `python3 -I -S -B dev/m05/test_render_m03_delivery.py`. [Résultats vérifiés](qa/m03_delivery_webkit_receipt.json) : trois largeurs 320/393/430 px macOS WebKit, pas de débordement ; 3 témoins détectés et 5 groupes de tests Python. Rien n’est installé ou déployé.

La même enveloppe peut être passée à `m03-delivery-zoom-json` au lieu de `m03-delivery-json` pour la recette à **200 % de zoom de page**. Les trois largeurs restent lisibles sans défilement horizontal. À 393 px, WebKit arrondit les deux métriques de largeur différemment ; la vérification compare désormais largeur de mise en page et largeur de défilement. Les trois témoins volontairement trop larges sont toujours détectés. Ce test n’est pas un pincement tactile ni un réglage d’accessibilité d’iOS.

## Afficher l’attente et le STOP sans recycler une remise

L’adaptateur [render_m03_status.py](render_m03_status.py) présente huit cas : remise vérifiée, attente, STOP, réponse trop ancienne, interruption, remise non prouvée, demande non reconnue ou demande non admise. Seule la remise reliée à la demande et à la tentative attendues affiche les preuves et chiffres. Les autres cas remplacent l’écran avec un statut explicite, même si le transport contient encore l’ancienne remise.

Le futur canal fournit l’identité attendue, les empreintes et le dernier numéro de STOP accepté **indépendamment** du contenu à afficher. Le contrôle ci-dessous ne simule ni ne remplace la vérification serveur du STOP et n’ajoute aucun déploiement. La perte ou le retard d’un état courant n’est jamais présenté comme une nouvelle exécution.

```sh
git cat-file blob 5f1c2e2c4a89887f8044738a18e732875d4968d8:dev/m03/fixtures/historical-readback.synthetic.json \
  | python3 -I -S -B dev/m05/test_render_m03_status.py --emit \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m03-status-json
```

[Reçu de vérification](qa/m03_status_webkit_receipt.json) : 24 affichages WebKit macOS aux largeurs CSS 320, 393 et 430 px, dont 21 remplacements d’une remise déjà visible dans la même vue. Aucun ancien chiffre ni empreinte dans le DOM stabilisé des écrans d’attente, de refus ou d’arrêt. Trois débordements témoins détectés. Sans `--emit`, le test Python vérifie les quatre groupes de contrats déclarés.

La même séquence passe aussi à 200 % de zoom de page : utiliser `m03-status-zoom-json` au lieu de `m03-status-json`. Le rendu garde le même contraste entre une remise vérifiée et une absence de contenu. Ce n’est pas un geste tactile ni un réglage d’accessibilité de Safari iOS.

## Lire les vrais résultats des deux copies du projet

La [vue des copies du projet](m01-copy-results-preview.html) reprend le [résultat exact de M01](https://github.com/fahimahmedb/JARVIS/blob/c12b7916388efb321e94cb175fbe37fb1345a5ef/evidence/dot/m01-ordinary-service-20261217/real-document-results.json) sur `ROADMAP.md` et `MANDAT.md`. Elle préserve le **zéro** de correspondance et l’affiche comme un vrai résultat, pas comme un échec. Aucun texte documentaire n’est ajouté au reçu, aucune copie nouvelle n’est lue et aucun texte n’est demandé au modèle. Ce n’est ni un traitement natif continu, ni une livraison privée : elle provient de la copie de recette autorisée déjà vérifiée par M01.

```sh
git cat-file blob c12b7916388efb321e94cb175fbe37fb1345a5ef:evidence/dot/m01-ordinary-service-20261217/real-document-results.json \
  | python3 -I -S -B dev/m05/render_m01_copy.py --commit f4c015a33d55eaba33e0dae5d721d2738740f29a \
      --receipt-sha256 e9dafea9d8e1715a98a308988e8a6809bccf50408a447859c7a390d82727f369 --webkit-json \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m01-copy-json
```

[Reçu M05](qa/m01_copy_webkit_receipt.json) : trois largeurs CSS, deux niveaux de zoom (100 % et 200 %) ; le navigateur a relu les quatre nombres attendus (4, 3, 0, 2), deux rubriques de preuve et l’absence de débordements. Le mode `m01-copy-zoom-json` rejoue à 200 %. Pour les tests de liaison et de portée, passer le même reçu M01 à `python3 -I -S -B dev/m05/test_render_m01_copy.py`.

## Restituer une réponse métier M04 sans références privées

La [vue mobile du lot 06](m04-l06-answer-preview.html) affiche d’abord la réponse à la question utile : cinq tests archivés ne démontrent pas une activation réelle. Elle affiche les trois réponses historiques issues de la [commande de relecture M04](https://github.com/fahimahmedb/JARVIS/blob/2f8b24e16aae84b5c26b90e62ad5777cb8cf7d33/dev/m04/REDACTED-ANSWERS.md) sans exposer ses identifiants de référence ni sa sortie de résolution privée. La réponse métier est déjà relue ; cette étape ne rouvre aucun fichier source, ne rejoue aucun test et n’appelle aucun modèle.

Après génération locale de la sortie complète avec la commande M04 (sans `--question` ni `--private-reference`), la passer sur l’entrée standard de :

```sh
python3 -I -S -B dev/m05/render_m04_l06_answer.py \
  --answer-sha256 e7860b275555a6087e925fe90eb913b28286375d80aff49ca71439813e22576e --webkit-json \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m04-l06-json
```

[Reçu de vérification](qa/m04_l06_webkit_receipt.json) : trois largeurs CSS, zoom de page 100 % et 200 %, deux rubriques manipulables à chaque largeur ; la réponse sur l’absence de preuve d’activation reste visible sans ouvrir les détails. Ni les références privées ni les champs de résolution n’entrent dans le DOM. Supprimer `--webkit-json` pour produire le HTML, ou utiliser `m04-l06-zoom-json` pour refaire la mesure à 200 %.

## Distinguer présence du service, reprise et remise

La [vue historique du processus JARVIS](m01-presence-preview.html) montre séparément trois preuves. M01 a observé un processus local avant résultat, puis le même processus après un résultat de test, puis son arrêt sur STOP. Une observation périmée ou liée à un autre processus a été refusée. Aucun de ces signaux n’atteste la reprise d’une tâche interrompue, ni l’arrivée d’une remise sur iPhone.

```sh
git cat-file blob 30a6795ca4f714a2761140af99c11cc6c2b1a24c:dev/m01/worker-heartbeat-dev-receipt.json \
  | python3 -I -S -B dev/m05/render_m01_presence.py --receipt-sha256 d959def3d6c2ea37ccfc96fde3820c2e754e9bdda90f52fed6695b6ab40aa9fd --webkit-json \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m01-presence-json
```

[Reçu M05](qa/m01_presence_webkit_receipt.json) : le **vrai planificateur local DEV** a été rejoué en scratch avec une tâche inoffensive, et sa sortie normalisée correspond au reçu de M01. Les quatre vues ont été vérifiées à 320/393/430 px et aux zooms 100 % et 200 %. Le mode `m01-presence-zoom-json` rejoue à 200 %. Pour sortir un seul HTML, remplacer `--webkit-json` par `--stage after_receipt`. La date de disponibilité actuelle reste inconnue : cette vue ne lit ni le processus Oracle ni un résultat privé.

## Consulter les six vues dans un dossier unique

Le [dossier mobile autonome](mobile-dossier-preview.html) réunit la présence observée du service, la reprise de la file, la remise M03, le résultat concret des copies M01, une recherche sans occurrence et la réponse relue M04. Le sommaire relie les six sections, et chaque section renvoie au sommaire. Les pages sources sont épinglées par leurs blobs Git ; une source manquante ou modifiée empêche l’assemblage. Il n’y a ni script, ni appel réseau, ni référence privée dans le dossier. Ouvrir la sortie HTML hors ligne ne déclenche aucune action JARVIS.

```sh
python3 -I -S -B dev/m05/render_mobile_dossier.py --webkit-json \
  | osascript -l JavaScript dev/m05/qa/webkit_dossier.js
```

Sans `--webkit-json`, l’assembleur écrit le HTML. Ajouter `zoom-200` à la commande WebKit pour le deuxième profil de zoom. [Reçu du dossier mobile](qa/mobile_dossier_webkit_receipt.json) : mêmes octets dans le clone temporaire et dans WebKit Mac ; 36 allers-retours entre sommaire et sections, 42 ouvertures/fermetures de détails, aucun débordement à trois largeurs aux zooms 100 % et 200 %. Les six débordements témoins restent détectés. Ce dossier représente un parcours de consultation, pas la réception d’un résultat via le canal privé.

### Après un arrêt : reprendre le travail sûr, isoler la tentative incertaine

La [vue Reprise](m03-queue-history-preview.html) est tirée du [témoin exact de la file M03](https://github.com/fahimahmedb/JARVIS/blob/49ba6c93115a8dd46e69803a9b34a9243e1832f0/dev/m03/evidence/queue-witness-hardened.synthetic.json). Dans l’essai, une demande jamais commencée a été prise en charge une seule fois après STOP puis reprise ; une tentative interrompue sans résultat certain a été isolée et n’a pas été rejouée. Le témoin est lié à une remise déjà vérifiée mais ne prouve pas une reprise du calcul documentaire ni une nouvelle livraison iPhone. Les identifiants internes ne sont pas affichés.

## Ne pas réafficher une ancienne remise quand la consultation change

Le [composant de présentation](delivery_presenter.js) efface la remise au début d’une nouvelle consultation, à la perte de connexion, quand la page est masquée, à expiration ou sur STOP. Une réponse arrivée en retard ne peut plus remettre l’ancien contenu à l’écran. Revenir après STOP exige une époque plus récente et **n’affiche rien** jusqu’à une nouvelle vérification. La demande, la tentative, l’empreinte et l’époque attendues restent distinctes du résultat présenté.

Ce composant ne surveille aucun serveur et n’accorde aucun droit. C’est le futur canal authentifié qui doit fournir une remise déjà vérifiée et l’identité attendue, et rejeter les états périmés en amont. L’affichage seul ne rend ni un service disponible ni une preuve actuelle sur l’appareil.

```sh
BLOB=82d08f2af0807c1263864eb55cafeff0408a4276
GIT_NO_LAZY_FETCH=1 git cat-file blob "$BLOB" \
  | python3 -I -S -B -c 'import json,sys; print(json.dumps({"source":sys.stdin.read(),"git_blob":sys.argv[1]}))' "$BLOB" \
  | osascript -l JavaScript dev/m05/qa/webkit_delivery_presenter.js
```

[Reçu des tests de présentation](qa/delivery_presenter_webkit_receipt.json) : 186 vérifications de comportement, sur trois largeurs CSS et deux zooms, plus six expirations observées via le vrai minuteur WebKit avec un délai court de recette. Le banc exige le blob exact avant exécution. Ajouter `zoom-200` à la commande WebKit pour la deuxième série. Les événements testés en DEV Mac ne remplacent pas une recette Safari iOS sur le vrai canal privé.

## Zéro occurrence n'est ni une panne, ni une mission terminée

La [vue historique](m03-literal-absence-preview.html) affiche uniquement le [reçu M03 épinglé](https://github.com/fahimahmedb/JARVIS/blob/dc04f315693314ac622bfbeaa55f5cfb65731a20/dev/m03/evidence/literal-absence.synthetic.json) : 3 pièces, 3 recherches couvertes, 0 occurrence. Cela ne conclut rien sur le reste du dossier. Les identifiants, empreintes et causes techniques restent hors de l’écran. Un état `DEV_NEGATIVE_WITHHELD` se traduit par « Lecture suspendue » sans chiffres ni détail ; un ancien reçu joint au message ne change rien au masquage.

```sh
git cat-file blob dc04f315693314ac622bfbeaa55f5cfb65731a20:dev/m03/evidence/literal-absence.synthetic.json \
  | python3 -I -S -B dev/m05/render_m03_literal_absence.py --mode history \
      --receipt-sha256 9c1e6236286ba9358a68ccaab5c62cfc8e5120ee5caff12e4228863d4159ce7c
```

Le composant de présentation distingue `kind: literal_absence` d’une remise : le prochain affichage attend séparément le type, l’identité et le SHA du rapport, ainsi que l’époque STOP. Il refuse un compte non nul présenté comme un zéro, un pin différent et une réponse arrivée après l'arrêt. Dans le banc Mac, 31 états par profil sont exercés (6 profils), et 6 expirations réelles effacent le résultat sans interaction. La preuve ne qualifie pas un état réel ni le canal privé.

### Vérifier le masquage à partir de la sortie réelle de M03

Le [témoin reçu après STOP puis reprise](https://github.com/fahimahmedb/JARVIS/blob/3356d5c24594f931d80975c20cc5d8abfac8802b/dev/m03/evidence/controlled-delivery-withheld.synthetic.json) a été produit par le service M03 DEV quand l’arrêt est intervenu entre validation et livraison. M05 vérifie l’identité de la même tâche dans les deux sorties avant de produire le test d’affichage. La vue ouverte avec **3/3/0** est remplacée dans **la même vue WebKit** par « Lecture suspendue ». Les six remplacements testés ne gardent ni compteurs, ni cause technique, ni identifiant à l’écran.

```sh
python3 -I -S -B dev/m05/prepare_m03_literal_views.py \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m03-literal-json
```

[Reçu de la transition](qa/m03_literal_withheld_webkit_receipt.json). Ajouter le suffixe `-zoom` **avant** `-json` (`m03-literal-zoom-json`) pour la mesure à 200 %. Ce n’est ni la suppression d’une copie exportée, ni une assertion d’état actuel, ni une livraison iPhone.

## Restituer les cinq états documentaires M04 sans les confondre

Le [brief L06](m04-l06-brief-preview.html) distingue prévu, testé dans un journal archivé, activation non établie, comptage historique et état actuel non vérifié. Le [brief de la remise de test](m04-readback-brief-preview.html) est un autre périmètre : 7 documents/7 références au lieu de 7/18. En l’absence de note, les trois réponses de fond restent « Source non fournie ». Les renvois éditoriaux du producteur et les chemins privés ne sont pas rendus.

```sh
python3 -I -S -B dev/m05/prepare_m04_brief_views.py \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m04-brief-json
```

[Reçu de vérification](qa/m04_documentary_brief_webkit_receipt.json). Le JSON éditorial L06 [publié par M04](https://github.com/fahimahmedb/JARVIS/blob/6f58c9af6f44db7470496db760d05d5696095779/dev/m04/evidence/l06-documentary-brief.json) a été reproduit octet pour octet ; le second JSON provient effectivement du reçu expurgé de lecture M03, sans note. Les deux vues ont été testées à 320/393/430 px, à 100 % et 200 % (`m04-brief-zoom-json`), sans référence privée visible. Le dossier mobile principal inclut le brief L06 et non le brief synthétique. Rien n’est produit sur le canal privé, et aucun état actuel n’est déduit.

## Ne pas garder un brief précédent quand rien n’est publié

Le [témoin exact de M04](https://github.com/fahimahmedb/JARVIS/blob/bbe7b046213b962421da1623158a2824899a0e85/dev/m04/evidence/native-documentary-review-l06.json) provient d’un vrai chemin agent/outil Hermes dans un essai à fournisseur simulé, sans appel de modèle. Il publie les cinq réponses historiques dans le cas valide et `publication: null` lorsque les références échangées sont refusées. La publication nominale donne le même HTML que la vue L06 déjà vérifiée. Le cas vide affiche [« Brief non disponible pour cette demande »](m04-brief-unavailable-preview.html), pas un zéro ni une mission en échec.

```sh
git cat-file blob bbe7b046213b962421da1623158a2824899a0e85:dev/m04/evidence/native-documentary-review-l06.json \
  | python3 -I -S -B dev/m05/render_m04_publication.py --receipt-sha256 7315b2ab4c6941ffc97897c1c31fce84fca1e636d5a90bb16cf9c5a31213875f --webkit-json \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m04-publication-json
```

[Reçu de vérification](qa/m04_brief_publication_webkit_receipt.json) : chacun des six remplacements se fait dans la **même vue** après l’affichage du brief nominal. Aucune réponse, aucun compteur et aucun renvoi précédents ne subsistent dans le DOM stabilisé. Utiliser `m04-publication-zoom-json` pour 200 %. Le refus de publier n’établit pas l’état d’un service et ne provoque aucune relance.

La même vue vide est vérifiée quand le [raccord SQLite M03→M04](https://github.com/fahimahmedb/JARVIS/blob/606ea52773d55394c4e801acc1d47e247c278cdf/dev/m04/evidence/dossier-readback-publication-fixture.json) ne publie rien après un STOP puis une reprise entre lecture et retour. Dans le cas nominal il restitue le brief **7/7** sans seconde tentative ; le résultat est identique à la vue de remise de test et n’est pas le L06. Dans le cas interrompu, la réponse précédente est retirée sans afficher sa cause, son comptage ou ses références. C’est le second cas réel de recette menant à la même vue neutre, distinct du rejet de références par Hermes.

```sh
git cat-file blob 606ea52773d55394c4e801acc1d47e247c278cdf:dev/m04/evidence/dossier-readback-publication-fixture.json \
  | python3 -I -S -B dev/m05/render_m04_publication.py --receipt-sha256 5b280f2d56c9d2593c13dae8d2b3615a26bf642a215e4fcee51591de981f2318 --webkit-json \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m04-readback-publication-json
```

[Reçu de vérification du raccord](qa/m03_m04_readback_publication_webkit_receipt.json) ; le mode `m04-readback-publication-zoom-json` teste à 200 %. Le contrôle du producteur est local et non atomique avec un futur envoi : le canal privé devra revalider son autorisation et STOP au moment de publier.
