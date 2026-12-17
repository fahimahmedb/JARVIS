# M05 · Comparer les résultats de plusieurs documents

[Passage au lecteur et à la vue R3, une source à la fois](R3.md) · [Journal R3](r3.log)

[Correction R3 : la relecture ne rouvre plus un détail d’une autre tentative](REFRESH.md).

[Vue des cinq demandes d’un passage autonome : quatre résultats et un blocage](AUTONOMY.md).

[Le lecteur R3 explique désormais pourquoi une remise est bloquée, sans ancien texte](BLOCKED.md).

[Sources R3 composées et verrouillées pour le prochain renderer](R3-SOURCE.md), sans lancer le build.

[Lecture des résultats conservés après disparition du dépôt et du cache de test](RECOVERY.md), avec refus des vieux chiffres si une pièce manque ou sous STOP.

**[Reproduire les quatre vues avec une seule commande locale](PREVIEW.md)**, ou ouvrir les captures prêtes à lire.

**Dernière intégration : [parcours exécutable M03 et recette M05](M03.md)** · [Comparaison](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/comparaison.html) et [lecture de A](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/consultation.html) de la même tentative, vérifiées face au [résultat](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/terminal.json). Les captures locales ci-dessous documentent les étapes antérieures.

**Sortie de la vue seule :** [comparison.html](comparison.html) (à télécharger et ouvrir hors ligne). [Exemple de lecture d’une source](consultation.html) ci-dessous. Les deux exemples proviennent de missions synthétiques différentes. Ils ne constituent pas une session en direct.

Question de l’essai : **quelles expressions figurent dans au moins deux contenus différents ?** Trois fichiers ont été examinés ; deux d’entre eux ont le même contenu.

| Expression | Résultat dans la sélection | Pourquoi |
|---|---|---|
| proof | Seuil atteint, 2 sur 2 | Trois chemins correspondent, mais les deux copies comptent une seule fois. |
| alpha | À compléter, de 1 à 2 sur 2 | Les deux fichiers qui correspondent ont le même contenu. La recherche n’a pas été demandée dans le troisième. |
| gamma | Sous le seuil, 1 sur 2 | Un seul contenu correspond ; une copie déjà examinée ne peut pas augmenter ce chiffre. |
| delta | Sous le seuil, 0 sur 2 | Aucune correspondance exacte dans ces deux contenus. Aucune conclusion sur une autre formulation. |

[Vue agrégée](render_brief.py) · [Test de comparaison](test_m05_comparison.py) · [Journal](comparison.log) · [24 empreintes Git, test compris](comparison-pins.json)

Cette fonction est destinée au contrôleur DEV qui a **déjà** retenu la comparaison de la sélection entière, le seuil et les trois ancrages séparés (tentative, profil et avis). Ce n’est ni une route ni une extension des droits d’une lecture à chemin unique. La vue ne reçoit pas de résumé éditable : elle appelle `reviewed_brief` sur les flux du même bail et l’avis M06, contrôle leur liaison et revérifie le bail après la mise en forme. Les expressions sont visibles, pas les chemins, extraits ni citations individuelles. Ni le nombre de correspondances ni le seuil ne prouvent la vérité ou l’indépendance des sources.

**Reproduction :** partir des 20 fichiers du montage ci-dessous, ajouter [`jarvis/m04_findings.py`](https://github.com/fahimahmedb/JARVIS/blob/ee40f714b4726265f676fb48d9da42531b0f18c7/jarvis/m04_findings.py), et à la racine [`test_m04_profiled_service.py`](https://github.com/fahimahmedb/JARVIS/blob/d6364ae4ad86954996f2dd42e1f455168338fcc0/dev/m04/test_m04_profiled_service.py), [`render_brief.py`](render_brief.py) et [`test_m05_comparison.py`](test_m05_comparison.py). Contrôler les 24 empreintes avant exécution puis utiliser la fonction shell indiquée plus bas : `essai -m unittest -v test_m05_comparison` et `essai test_m05_comparison.py --example | sha256sum`.

**Résultat :** 5/5 méthodes réussies, dont échange de deux flux, STOP SQLite après mise en forme, avis modifié, tentative différente, absence totale de requête et texte non interprété. Le témoin hors ligne fixe un identifiant synthétique pour obtenir une page reproductible : 4 138 octets, SHA-256 `88985e37745d218838f4d585b63e3ebd4a82909cffecaf5171a0f38b63e0fa5a`. Le consommateur doit conserver son propre identifiant de tentative et son avis courant ; les empreintes des pages varieront. Le [contrôle statique](check_static_layout.py) vérifie séparément les deux captures, les cinq références agrégées et les neuf références de lecture ; les sauts avant les cartes et le pied de page de la comparaison ne sont ajoutés que dans l’essai d’impression paginé. Aucun navigateur, appareil ou transfert de la recette du premier écran au second.

---

# M05 · Lire la réponse et sa preuve dans le tableau de bord DEV

**À essayer :** télécharger [consultation.html](consultation.html) et l’ouvrir localement. C’est le HTML produit par le cycle de test, pas une maquette, un état en direct ou une page publique. Le fichier ne contient que des données fictives, aucune commande, aucun script, aucun lien et aucune ressource distante. La liste « Voir les références » est repliable en HTML natif.

Dans `brief.txt`, « gamma » correspond à **une ligne**, citée avec sa position. « ABSENT_C » n’en trouve **aucune**. Le résultat ne décrit que la source sélectionnée, sans transformer un zéro local en absence générale ni la relecture M06 en preuve de vérité. Les cas « aucune recherche demandée », zéro et citation sont distincts.

## Parcours vérifié

1. Un dépôt Git synthétique local et le Store SQLite M03 admettent une tâche. Un seul bail est lié au profil, à l’objectif et aux trois chemins de la fixture.
2. M04 produit les pages, les recherches puis les flux exacts. M06 relit ces flux face aux octets synthétiques d'origine. Le test retient l'empreinte de l’avis **au moment de la revue courante**, indépendamment de la copie remise à la vue.
3. Le contrôleur sélectionne un seul chemin avec la version Git, la tâche et la liaison attendues. [`render_consultation`](https://github.com/fahimahmedb/JARVIS/blob/77a193d5800c20c5fa6354955ce5fc56cec89b55/jarvis/dashboard.py) réutilise le tableau de bord, vérifie l'avis et les octets de la projection, puis revérifie le bail avant de rendre le HTML. Pas de lecture documentaire supplémentaire, de second bail, de renouvellement ni de clôture.
4. Si l’objectif change, si le flux d’un autre chemin est substitué (même contenu), si l’ancre ne correspond plus, ou si un STOP est enregistré **pendant la mise en forme**, le résultat est refusé. Sous STOP le Store reste en `BLOCK / STOP_EFFECT_OUTCOME_UNKNOWN`, sans rejeu. L'appelant doit effacer la page précédente avant une nouvelle lecture et ne jamais réutiliser un HTML archivé comme autorité.

**Portée.** Le Git et SQLite, les modules de sélection, de production et de revue ainsi que le rendu sont réellement exercés dans le [test composé](test_m05_consultation_service.py). Le projet, les documents, l’autorisation, la résolution d’identité et l’identifiant de tentative sont synthétiques. Le contrôleur de test n’est ni une session authentifiée ni un stockage durable d’avis. Une empreinte annoncée par une archive ne suffit pas. Le tableau de bord ordinaire n’expose aucune route supplémentaire.

## Ce qui a été exécuté

[Journal](results.log) · [20 objets Git du test composé](pins.json) · [Changement et 9 tests unitaires](https://github.com/fahimahmedb/JARVIS/commit/77a193d5800c20c5fa6354955ce5fc56cec89b55)

| Étape | Observation et limites |
|---|---|
| Contre-épreuve | La fonction est absente sur la [base](https://github.com/fahimahmedb/JARVIS/tree/f4c015a33d55eaba33e0dae5d721d2738740f29a) ; le cas ciblé échoue comme attendu. |
| Vue et non-régression | 9/9 : comportement de la vue, texte, limites, refus, contexte ; M03 et M06 doublés. 18/18 sur les suites existantes de fraîcheur et de temps. La projection de base `e77afaed…` n'est pas la projection de la composition. |
| Composition | 4/4 méthodes incluant les refus et le STOP injecté ; CPython 3.12.16, SQLite 3.55.0, projection profilée `0fb21b03…`. Les 20 fichiers n’ont pas changé. |
| Recette distincte | [M06 : 7 méthodes](https://github.com/fahimahmedb/JARVIS/blob/94fe0971f3aa2110ff937fcc247fb53337c1a0eb/dev/m06/ACCEPTANCE.md), dont des tentatives différentes au même profil et un STOP à la dernière relecture. Le montage M06 utilise SQLite en mémoire et simule le stockage initial ; il inclut le résumé M04. [Autre consommateur M04](https://github.com/fahimahmedb/JARVIS/blob/ee40f714b4726265f676fb48d9da42531b0f18c7/dev/m04/test_m04_service_findings.py). Ces chiffres ne s’additionnent pas en score produit. |
| Rendu statique | [Contrôle facultatif](check_static_layout.py), PyMuPDF 1.26.6 et lxml 6.1.1. Mots attendus, neuf références entières et largeur du texte vérifiés sur trois boîtes continues (320, 393 et 430 points). En pagination uniquement, un saut avant les références évite une perte de texte observée à 320 × 666 avec MuPDF sans cette règle. Ce contrôle n’exécute ni Safari ni un simulateur et ne qualifie pas les interactions iPhone. |

La capture exacte fait **4 496 octets UTF-8**, sans LF ajouté, SHA-256 `3884a19a1ac01da8cb04d80ee2f91ce604fa1805f0a22860736a6133adccd96c`.

## Rejouer sans réseau dans une copie DEV isolée

Ne pas exécuter contre un projet réel. La branche de vue seule ne remplace pas les dépendances des autres mandats. Assembler uniquement les fichiers de [pins.json](pins.json) dans une copie jetable ; confirmer chaque objet avec `git hash-object --no-filters <fichier>`. Les valeurs sont des identifiants de blobs Git, pas des SHA-256 du flux.

- Pour le contrôleur, suivre les six étapes des [postimages M03](https://github.com/fahimahmedb/JARVIS/blob/e73eb162226d07c40111c6db275ae07dc0b12c42/evidence/dot/m03-fair-claim-20261217/ASSEMBLY.md). Placer `test_supervisor.py` et `test_document_bundle_fixture.py` à la racine de la copie. Utiliser la [projection Hermes profilée](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py), pas celle de la base.
- Copier [M04](https://github.com/fahimahmedb/JARVIS/blob/d6364ae4ad86954996f2dd42e1f455168338fcc0/jarvis/m04_mission.py), [M05](https://github.com/fahimahmedb/JARVIS/blob/77a193d5800c20c5fa6354955ce5fc56cec89b55/jarvis/dashboard.py) et [M06](https://github.com/fahimahmedb/JARVIS/blob/935578c49c64e07c9db7bff011ea911e77912f7f/jarvis/m06_review.py) sous leurs noms d’origine dans `jarvis/`. Les fichiers de référence `deploy/` et `tools/` indiqués dans la liste proviennent de la [base M06](https://github.com/fahimahmedb/JARVIS/tree/935578c49c64e07c9db7bff011ea911e77912f7f). Ne pas les modifier.
- Pour l’import de la fixture historique uniquement, `preflight_m04.py` à la racine contient la seule ligne `from jarvis.m04_mission import PROFILE, query_plan, observation_plan` terminée par LF. Placer aussi [le test de composition](test_m05_consultation_service.py) à la racine, en plus des 20 entrées.

Depuis cette copie DEV, avec Git et Python disponibles, sans optimisation des assertions :

```sh
essai() {
  env -i HOME="$PWD" TMPDIR="$PWD" PATH=/usr/local/bin:/usr/bin:/bin \
    GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_COUNT=2 \
    GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null \
    GIT_CONFIG_KEY_1=protocol.allow GIT_CONFIG_VALUE_1=never GIT_TERMINAL_PROMPT=0 LC_ALL=C \
    GIT_AUTHOR_DATE=2000-01-01T00:00:00+00:00 GIT_COMMITTER_DATE=2000-01-01T00:00:00+00:00 \
    "$(command -v python3)" -S -B "$@"
}
essai -m unittest -v test_m05_consultation_service
essai test_m05_consultation_service.py --example | sha256sum
```

Le journal enregistre l’exécution isolée en `-I -S -B` avec le répertoire jetable explicitement fourni à Python, puis l’appel à `example()`. Les deux commandes ci-dessus exposent les mêmes entrées depuis la racine préparée. La date Git fixe rend la fixture reproductible ; son commit `98c75a6f…` n’est pas celui du code JARVIS.

**Limite de remise.** Aucun déploiement, serveur, modèle, diagnostic, compte mobile ou appareil. Le parcours privé doit encore disposer du contrôleur et de la revue courante pour la même tentative, d’un récepteur autorisé qui ne conserve pas l’ancienne réponse, puis d’une recette du rendu dans son environnement admis et sur appareil réel. Aucun PASS n’est transféré à l’iPhone, à la restauration d’une session ou à la clôture d’une mission.
