# Lecteur représentatif L06 : 7 pièces, 19 recherches, 696 062 octets

Le plafond à 524 288 vient du pont M04 incorporé par M03, pas du contrat général de lecture : au même historique, `jarvis/core.py` fixe `MAX_BYTES` à 1 MiB et le dossier borné possède un plafond cumulé propre. Le réglage **par défaut reste 524 288**. Ce candidat DEV exige une option détenue par le contrôleur, `max_file_bytes=661023`, sur les deux lecteurs. Aucun choix n’est accepté au-delà de 661 023 ; le total de 2 097 152 reste dur. Aucune valeur n’est tirée de la demande ou du modèle.

La fixture réutilise `run_dossier.material()` et les sept tailles réelles du plan, ainsi que ses 19 littéraux ; elle ne lit que les octets générés. Les deux lecteurs relisent le fichier complet et recalculent ses empreintes, toutes consignées par la fixture. `make_local_git_size_inspector` ne lit que les métadonnées (arbre au commit et taille de l’objet Git) ; l’autorité d’admission et la borne avant prise appartiennent à M03.

**Exécuté : 16/16**. Limites en octets : 524 288 + 1 refusé par défaut ; accepté avec le réglage ciblé ; 661 023 et le lot représentatif passent ; 661 024 refuse. 2 097 152 cumulés passent, +1 refuse. Contre-épreuves commit et STOP au troisième fichier sans passage au quatrième. Les 11 contrôles précédents restent verts.

`python3 -B -m unittest -v dev.m04.test_l06_representative_reader dev.m04.test_git_document_fixture dev.m04.test_authorized_document_reader`

Consommateur suivant : M03 exécute sa vraie file signée sur le même blob et le même profil ; M06 recalcule indépendamment. Ce reçu de composant n’est ni le reçu de M03 ni la lecture du dossier réel. Aucun changement de STOP, C2, autorité, production ou Oracle.

## Consommation par la file signée et contrôles complémentaires

- [Lecteur et générateur réellement consommés](https://github.com/fahimahmedb/JARVIS/commit/e5f0f2bb9603a8084b2667a52bc5abf2e9759dde). [Test de la file M03](https://github.com/fahimahmedb/JARVIS/blob/f05650fceb5bf92142e70a553216ba315360894a/tests/test_m03_authorized_documents.py) et [reçu immuable](https://github.com/fahimahmedb/JARVIS/blob/dd6fbc170e564190e78615f680379a0e7e8ad3f0/dev/m03/evidence/l06-representative-queue.synthetic.json), empreinte de remise `a51ddc95…`. **17/17 M03**, 7 pièces, 19 recherches, 696 062 octets, 2 lignes / 2 occurrences, 1 bail après fermeture du processus de dépôt. Avec le réglage strict d’origine, refus avant bail. Les 10 lignes / 17 occurrences de la variante structurelle étaient un jeu différent.
- **18 tests M04 de lecture** désormais : un dernier octet changé à taille et comptage égaux fait refuser la vérification ; le préflight Git appelle seulement `cat-file -s`, sans corps. Code lecteur et fixture inchangés. **4 tests d’avis** sur la branche [séparée](https://github.com/fahimahmedb/JARVIS/pull/130) : l’avis ne dérive pas du comptage.

Aucune pièce d’origine ni service n’a été ouvert. Prochain consommateur : M05 pour l’affichage du reçu synthétique distinct de l’avis historique ; M06 pour la vérification indépendante. Aucune admission sémantique ou déploiement ne découle de cet essai.
