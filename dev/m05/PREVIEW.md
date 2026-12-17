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
