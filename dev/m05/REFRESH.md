# M05 · Deux tentatives peuvent rendre les mêmes octets

**Résultat visible :** après « Actualiser », la nouvelle synthèse reste lisible mais le détail brut ne se rouvre plus tout seul. Le bouton de la nouvelle lecture peut l’ouvrir. Le bouton de l’ancienne lecture ne le peut pas.

Ce comportement protège la séparation des tentatives sans prétendre vérifier la session. Le [candidat M03 assemblé](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/RECEIPT.md) a exécuté **deux missions de test distinctes**. Même sélection, même document et même SHA-256 du flux. Identifiants de tentative et d’avis M06 différents. Une nouvelle preuve ne prolonge donc pas nécessairement la précédente.

| Essai | Comportement observé dans le composant historique/exact puis corrigé |
|---|---|
| Deux tentatives, mêmes octets | Avant : le détail se rouvre. Après : la synthèse s’affiche, le détail reste fermé. |
| Nouveau geste | Le bouton actuel ouvre exactement le document décodé. Le geste prélevé sur l’ancienne lecture reste sans effet. |
| Réponse identique et contrôle périodique | Le délai historique reste 8 secondes. Le scénario avance le callback dans le harnais ; il n’allonge pas la fenêtre de lecture. La preuve brute reste fermée après chacune des relectures ; le résumé reste disponible sur succès. |
| Réponse 200 tardive puis 401 | Les anciennes lectures sont annulées, aucun résultat ne revient, aucun nouveau GET sur un refus. |
| Cas existants | 7/7 scénarios du harnais : affichage, événements de fenêtre, refus, données inconnues, réseau et déconnexion inchangés. Ils ne constituent pas une recette native. |

**Pourquoi ce choix.** Le contrat R3 actuel ne fournit pas d’identité de tentative de confiance. Ajouter dans le document un champ qui s’autodéclare courant recréerait l’erreur. Le [diff proposé](r3-refresh.patch) réduit le changement à la préférence d’ouverture locale et adapte le cas de recette natif qui supposait la réouverture. Aucune modification du parseur documentaire, des GET, du canal, de la fréquence de vérification ou de l’autorisation. Le compromis : le lecteur doit rouvrir le détail après une relecture, même si les octets sont identiques. Une préférence mémorisable nécessiterait un lien de continuité validé indépendamment du document **et** une lecture effectivement autorisée. En l’absence de ces preuves, ne pas présenter le retour comme une validation de session ou un mécanisme d’authentification.

## Répéter en DEV isolé

[Deux cycles et cas témoin](capture_same_r3.py) · [Capture synthétique](r3-refresh-fixture.json) · [Rejeu du composant](replay_r3_refresh.py) · [Journal](r3-refresh.log). Copie jetable du [candidat M03](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/RECEIPT.md), Python 3.12.16 et SQLite 3.55.0. Pour rejouer avec d’autres identifiants fictifs, ajouter [capture_same_r3.py](capture_same_r3.py) à la racine du candidat et lancer `python3 -S -B capture_same_r3.py` ; chaque lancement produit deux nouvelles tentatives. Le même flux Git est exigé. Voir [empreintes de sources](r3-refresh-pins.json). La capture est uniquement pour l’essai, hors ligne.

Sur la capture fixe, utiliser les fichiers locaux exacts : [overlay R3](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch), [harnais](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/component-witness.mjs), [fixture du harnais](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/component-fixture.json). Le contrôleur d’empreintes refuse les autres entrées. Le scénario charge les deux réponses issues des vrais cycles de fixture dans le même canal de lecture simulé ; les champs d’état et horodatages du composant restent des doubles.

```sh
for phase in BEFORE AFTER HISTORICAL_AFTER; do
  python3 -ISB replay_r3_refresh.py "$phase" "$OVERLAY_R3" "$HARNAIS_R3" "$FIXTURE_R3" \
    r3-refresh.patch < r3-refresh-fixture.json || exit
done
```

Le test a réellement exécuté le bloc `replay` sur les octets épinglés en mémoire, avec Node 24.24.0 et Babel du paquet préinstallé Playwright 1.62.1. `BEFORE` doit constater le défaut ; `AFTER` vérifie les cinq groupes ci-dessus ; `HISTORICAL_AFTER` réemploie le harnais historique et ne compte pas comme un nouveau test e2e. Le diff entier a aussi été appliqué et relu dans une copie jetable ; le nouveau test TSX compile en syntaxe Babel, sans exécuter Vitest. Les modules React/DOM et la réponse 401 sont simulés. Aucun renderer, réseau/appareil ou ouverture de session. Ce diff n’est pas appliqué au candidat natif.

**Prochaine frontière :** confirmer la livraison du vrai renderer et la remise par le canal privé prévu, puis faire une revue distincte et une recette en environnement admis. Un PASS de présentation n’est pas un PASS iPhone, un canal de commande ou une permission de reprise.
