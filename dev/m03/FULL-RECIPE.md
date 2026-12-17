# Démonstration DEV reproductible M03–M04–M06–M05

Depuis un clone privé qui **possède déjà** les commits épinglés, sur cette branche :

```sh
python3 -I -S -B dev/m03/full_recipe.py --git-repo .
```

La commande vérifie les **24 objets Git exacts** du manifeste, puis n'exécute que cette composition dans un répertoire temporaire :
1. M04 produit un reçu sur sept documents créés pour le test ; M06 recalcule les observations.
2. M03 supprime la capture de test et relit, depuis un nouveau contrôleur, **la même remise octet pour octet**.
3. Le vrai planificateur DEV durci vérifie un ticket expurgé dérivé de cette remise : STOP protège la tentative en vol ; une autre tâche jamais lancée produit une seule preuve après RESUME et restauration.
4. Le renderer M05 crée la page avec cette même remise et vérifie que ses octets sont ceux des **essais WebKit macOS archivés** à 320, 393 et 430 points. Aucun nouveau contrôle WebKit en direct n'est exécuté par cette commande.

`--emit-html` imprime seulement la vue synthétique, si tu veux l'ouvrir. Par défaut tu obtiens un compte rendu JSON vérifiable. Si un objet est absent du clone, la commande s'arrête sans téléchargement et ne lit pas la copie de travail. `--assembly CHEMIN` accepte seulement un ensemble exact de fichiers déjà acquis correspondant au même manifeste; il ne substitue pas un code non épinglé. Les écritures et les petites bases le temps de l'essai restent dans des répertoires temporaires.

[Reçu de la recette](evidence/full-recipe.synthetic.json) : trois tests réussis, dont le refus d'un renderer changé avant exécution. Le test de bout en bout a utilisé les **24 bons blobs obtenus du dépôt** dans une composition temporaire et vérifiés ; le chemin de lecture Git locale a été éprouvé séparément sur un Git fictif, en montrant que modifier le fichier de travail ne change pas l'objet épinglé. Le résumé joint garde ces deux preuves séparées.

Le [dossier réel déjà lu manuellement](evidence/l06-manual-real-report.redacted.json) et les diagnostics texte/outils Hermes ne sont pas consommés par cet essai. Rien n'est déployé. Ce n'est ni une mission réelle, ni une validation iPhone, ni l'essai Qwen avec un outil.
