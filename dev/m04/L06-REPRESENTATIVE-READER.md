# Lecteur représentatif L06 : 7 pièces, 19 recherches, 696 062 octets

Le plafond à 524 288 vient du pont M04 incorporé par M03, pas du contrat général de lecture : au même historique, `jarvis/core.py` fixe `MAX_BYTES` à 1 MiB et le dossier borné possède un plafond cumulé propre. Le réglage **par défaut reste 524 288**. Ce candidat DEV exige une option détenue par le contrôleur, `max_file_bytes=661023`, sur les deux lecteurs. Aucun choix n’est accepté au-delà de 661 023 ; le total de 2 097 152 reste dur. Aucune valeur n’est tirée de la demande ou du modèle.

La fixture réutilise `run_dossier.material()` et les sept tailles réelles du plan, ainsi que ses 19 littéraux ; elle ne lit que les octets générés. Les deux lecteurs relisent le fichier complet et recalculent ses empreintes, toutes consignées par la fixture. `make_local_git_size_inspector` ne lit que les métadonnées (arbre au commit et taille de l’objet Git) ; l’autorité d’admission et la borne avant prise appartiennent à M03.

**Exécuté : 16/16**. Limites en octets : 524 288 + 1 refusé par défaut ; accepté avec le réglage ciblé ; 661 023 et le lot représentatif passent ; 661 024 refuse. 2 097 152 cumulés passent, +1 refuse. Contre-épreuves commit et STOP au troisième fichier sans passage au quatrième. Les 11 contrôles précédents restent verts.

`python3 -B -m unittest -v dev.m04.test_l06_representative_reader dev.m04.test_git_document_fixture dev.m04.test_authorized_document_reader`

Consommateur suivant : M03 exécute sa vraie file signée sur le même blob et le même profil ; M06 recalcule indépendamment. Ce reçu de composant n’est ni le reçu de M03 ni la lecture du dossier réel. Aucun changement de STOP, C2, autorité, production ou Oracle.
