# M06 · Recette du parcours de lecture DEV

**Résultat observé** : trois chemins consultables séparément sur le même avis. En soumettant un mot présent dans deux chemins qui contiennent le même fichier, le résumé ne le crédite qu’une fois. J’ai vérifié le rendu HTML par lecture de son texte et de ses références, sans navigateur, téléphone, gestionnaire de versions local ni réseau.

[Essai exécutable](check_consultation.py) · [Terminal des 7 méthodes](consultation.log) · [21 empreintes Git des modules](consultation-pins.json)

## Ce que l’on peut faire

Le test utilise `Prepared.bind`, puis `consume_profiled` et `review_inputs`, la revue M06 et, sur les mêmes données, `reviewed_brief`, `select_current_projection` et `render_consultation`. Ce parcours ne repasse ni par le modèle, ni par une seconde attribution. Le résumé dénombre des contenus distincts, pas des sources réputées indépendantes.

- **Même contexte.** Le nominal produit huit observations M04 : cinq pages puis trois recherches. On peut consulter A, B ou C avec la citation et le SHA-256 du flux exact de ce chemin. Les trois vues n’ajoutent aucune lecture et ne créent pas de reçu de clôture. L’unique liaison reste historique ; le bail de la fixture est encore en état `LEASED`.
- **Décision utile.** Deux chemins A et B contiennent les mêmes octets. Ils correspondent tous les deux à « alpha ». Au seuil de deux contenus, sans recherche de ce terme dans C, le résultat est `UNKNOWN` [1,2]. Avec recherche négative dans C, le résultat est `BELOW` [1,1]. Au seuil d’un seul contenu, il est `MET` sans relire un document. Changer de seuil n’accorde aucun droit ni crédit de vérité.
- **Absence.** Aucune demande sur C n’affiche ni nombre de lignes, ni référence de flux, ni citation. Une recherche infructueuse dans C affiche zéro et un flux, sans citation.
- **Refus.** Échanger deux chemins du même blob, utiliser un avis d’une autre tentative alors que la liaison historique est identique, supprimer l’événement, changer la révision, arrêter le projet ou déclencher le STOP global au dernier contrôle avant remise empêche la restitution. Une empreinte auto-déclarée ne constitue toujours pas une autorité : l’empreinte attendue doit venir du contrôleur, indépendamment de la copie.

## Reproduire sur la composition exacte

Dans une copie synthétique isolée de [la base](https://github.com/fahimahmedb/JARVIS/tree/f4c015a33d55eaba33e0dae5d721d2738740f29a), employer les 21 fichiers de la liste d’empreintes. Seuls les suivants ne sont pas ceux de cette base :

| Éléments | Source exacte |
| --- | --- |
| `jarvis/{core,supervisor,document_bundle_fixture}.py` | [postimages M03 après les six étapes de l’assemblage fair-claim](https://github.com/fahimahmedb/JARVIS/blob/e73eb162226d07c40111c6db275ae07dc0b12c42/evidence/dot/m03-fair-claim-20261217/ASSEMBLY.md) |
| `jarvis/hermes_document.py` | [projection du profil 0fb21b03](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py) |
| `jarvis/m04_mission.py`, `jarvis/m04_findings.py` | [M04](https://github.com/fahimahmedb/JARVIS/tree/ee40f714b4726265f676fb48d9da42531b0f18c7/jarvis) |
| `jarvis/dashboard.py` | [M05](https://github.com/fahimahmedb/JARVIS/blob/77a193d5800c20c5fa6354955ce5fc56cec89b55/jarvis/dashboard.py) |
| `jarvis/m06_review.py` | [M06](https://github.com/fahimahmedb/JARVIS/blob/935578c49c64e07c9db7bff011ea911e77912f7f/jarvis/m06_review.py) |

```sh
python3 -B -m unittest discover -s dev/m06 -p check_consultation.py -v
```

La commande suppose la composition ci-dessus, pas la seule branche de recette. Exécution enregistrée : CPython 3.12.16, SQLite 3.55.0, `-I -S -B`, sources et modules chargés en mémoire. Les lectures des fichiers locaux de référence Hermes sont servies par leurs octets vérifiés ; aucune substitution de la décision de citation. Le test isolé de la première livraison M06 utilisait la projection de la base (`e77afaed…`), pas celle du profil sélectionné ici. Les deux ensembles de tests ont des portées différentes ; ne pas additionner une réexécution des mêmes cas.

**Frontière de preuve.** Le stockage de test repose sur SQLite mémoire avec le schéma et la requête active de M03. La ligne de bail de départ, la provenance, la résolution d’autorité, le numéro de tentative, le HEAD et le support de stockage sont simulés. Le code de liaison, les pages, les recherches, la vérification des citations, le résumé et le HTML sont réellement exécutés. Ce test n’est ni le contrôle du Store sur disque ni celui du cycle complet du superviseur ni une preuve de reprise, d’accès réel, d’usage sur iPhone ou de validation sémantique. Aucune clôture. L’avis n’est pas une recette indépendante de son propre auteur ; le constat séparé porte sur les consommateurs M04/M05 et le passage de la preuve.
