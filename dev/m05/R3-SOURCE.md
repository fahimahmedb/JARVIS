# M05 · Sources du renderer R3 prêtes à remettre, paquet non construit

La [composition exacte](r3-source-manifest.json) réunit désormais la vue sans document, la fermeture du détail après une nouvelle lecture et la présentation du dossier bloqué à la relecture. Le montage produit **quatre postimages** dans l’overlay existant. Les empreintes des **16 entrées** concordent dans le préparateur, le contrôle terminal et le builder. L’empreinte de l’overlay calculé est `80d5bbd6a47e1ebc2d3a00dffb8691d1366310ec`. Aucun prérequis iPhone ou contrôle d’accès n’a été contourné.

| Partie | Postimage vérifiée |
|---|---|
| Lecteur et validation de forme | `054b9f76a44b96111cc266dd086c8147d6adfd72` |
| Préférence d’ouverture liée à la lecture actuelle | `762346a31754d5ec3eea62209a8bb2a4055f6cdb` |
| Vue et motif explicite de relecture non confirmée | `b68b7748c5675ab4ab2acecb3cb18251a8be4f3f` |
| Recette native proposée : [diff complet](r3-native-tests.patch) | `3ca9eae9b88788ac90a3fad9425aa790b433978a` |

**Réception :** l’inventaire calculé compte 6 754 fichiers, 81 687 287 octets (+6 099 depuis le R3 sélectionné), pas un inventaire observé après build. Les garde-fous du writer/build existants, les quotas, le script auxiliaire et la fixture de projection (y compris l’absence de LF final) restent inchangés. Les lignes modifiées dans les deux générateurs alignent les empreintes, le compte d’octets du stock et le titre exact du cas de relecture. Le banc natif conserve **11 titres** et le contrôle refuse l’ancien titre, un cas sauté, un titre dupliqué, un autre fichier et quatre autres rapports synthétiques trompeurs. Seul le prédicat de lecture de rapports est exercé ; aucun rapport fictif n’est qualifié comme recette native.

[Journaux de composition et des 7 entrées falsifiées refusées](r3-source-compose.log) · [4 modules compilés en syntaxe Babel uniquement](r3-source-ts.log). La recette [bloque la remise sans document et distingue le dossier voisin](BLOCKED.md), et [teste deux tentatives aux mêmes octets](REFRESH.md). Les outils historiques ne sont **ni écrits ni lancés** : leurs candidats et le manifeste calculé sont des chaînes en mémoire. Aucun build, npm, navigateur, React/DOM, WebKit ni appareil.

## Vérifier l’assemblage hors ligne

[Script de composition](prepare_r3_source.py) avec CPython 3.12.16. Fournir, dans l’ordre, des copies locales exactes du [writer historique](https://github.com/fahimahmedb/JARVIS/blob/c604582c2da0775ef9ae162db14d9c618f748bd8/evidence/lot-09/m05-r3-composed-candidate-relay-20261216/m05-stage-native-tmpfs.py), du [builder historique](https://github.com/fahimahmedb/JARVIS/blob/c604582c2da0775ef9ae162db14d9c618f748bd8/evidence/lot-09/m05-r3-composed-candidate-relay-20261216/m05-build-native-tmpfs-r3.py), de [l’overlay R3 sélectionné](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch), du [diff état seul](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/status-only-proposal.patch.txt), des [tests natifs composés](r3-native-tests.patch), du [diff relecture](r3-refresh.patch) puis du [diff blocage M06](r3-block-reviewed.patch). Le script s’arrête si un seul fichier diffère, vérifie les titres et préserve le seuil de réception existant.

```sh
python3 -ISB prepare_r3_source.py "$WRITER" "$BUILDER" "$OVERLAY_R3" "$ETAT_SEUL_PATCH" \
  r3-native-tests.patch r3-refresh.patch r3-block-reviewed.patch
```

**Obstacle précis.** Sur le dépôt GitHub privé vérifié : pas de run Actions, d’artefact ou de release disponible au moment de la vérification. La [preuve d’un ancien renderer](https://github.com/fahimahmedb/JARVIS/blob/8c308fb9a99702019d884c518232641af0e45fe1/evidence/lot-09/m05-relay-portable-renderer-latency-20261213/BUILD_RECEIPT.md) n’est pas le paquet R3 : [l’archive liée](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/RECEIPT.md) ne contient que des pièces de preuve, ni index ni ressources exécutables. Cela ne dit rien d’un paquet hors de GitHub. Le prochain geste utile n’est pas de rallumer le téléphone ni d’improviser un build : faire remettre ou produire le renderer de **cet assemblage** dans l’environnement de build/recette déjà admis, avec son reçu et ses octets exacts, puis le vérifier avec la [garde de réception](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/tools/m05_renderer_preflight.mjs). Ensuite seulement : exécuter les onze scénarios réels et une recette privée avec le navigateur ou l’appareil prévu. La voie de lecture authentifiée doit aussi faire l’objet d’une preuve séparée.
