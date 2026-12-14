# M05 — appui OWNER, contrôle hors hôte des archives de staging

Statut : PASS_LOCAL_ARCHIVE_BUDGET_FIXTURE_ONLY. Pas d'acquisition, extraction réelle, build, DOM, service, changement de droit ou admission native.

Sources exactes : reçu M05 6b0f245aaa0e6b2d11518b9d566447c2c51ddbd8 blob 78e1cb118a3fc2c829cf919d877a68319ffd7e75 ; reçu pins f03210c384bb39b5065dda9b624ce38954012334 ; source_slice a9c7c3ad08026dd35d0c023a43e39fdafccee2eb. Revue M01 7684133816. Delta indépendant annoncé 7684225240.

Nouvelle preuve hôte en lecture seule : PID847322 terminé, apt-cache montre libatomic1 arm64 noble-security 14.2.0-4ubuntu2~24.04.2, 11602 B, SHA256 35d7ecdc48adf16588aaff2e502e1ad524adc122bdeb2a77671582b33f6ef5e6 exactement historique. URL de l'index : http://ports.ubuntu.com/ubuntu-ports/pool/main/g/gcc-14/libatomic1_14.2.0-4ubuntu2~24.04.2_arm64.deb ; disponibilité réelle du corps et HTTPS UNKNOWN. Aucun paquet installé. Détail #7684215955. Tentative d'acquisition publique Hermes hors hôte : refus du téléchargement URL non visualisée, ouverture officielle indisponible. Aucun octet acquis, ne pas rejouer ce canal.

Le cap agrégé historique 95000000 B laisse 38057108 B pour source et autres corps après les quatre pins toolchain (56942892 B). Un cap individuel ne suffit pas : une somme ou des tentatives partielles dépassent le total même avec des archives individuellement admissibles.

## Livrables réutilisables

- m05_archive_budget.py : commit 2b62c152f3126c3c3f62f5bbaa57e6506f70458d, blob 001d512d8623c27d188e884d045823eb4d012e32, SHA256 87147cdfd7f7007ef1983fffc2db75afd5e89feec910a0fa397f984a9996fb97.
- test_m05_archive_budget.py : commit 0156721c8181baabde0a5860a3e12f2e43000bd4, blob b08619e08f5f0a91063c6642b4ff3ad3b6528248, SHA256 bbeb8dc691504b4b8abbe75ce59c7971dc330e60dace6ada4d465a2d2d1e0e65.
- Les deux blobs distants relus et identiques aux blobs locaux testés.

Terminal primaire réel conteneur local Python3.13.5 PID428, 10/10 unittest OK 0.039s, TEST_EXIT=0 et git hash-object/SHA256 imprimés. Commande : depuis le dossier des deux fichiers, python3 -B test_m05_archive_budget.py. Tests sur vrais petits fichiers temporaires et paramètres synthétiques, plus calcul des pins historiques : budget exact, tentatives partielles, doublon rôle, compteur sous-estimé, nominal, dépassement agrégé, même taille/hash faux, fichier manquant/taille, symlink/hardlink, source vide. Aucun archive native lue ni téléchargée.

## Raccord minimal (optionnel)

Réutiliser body_limit(role, accepted, received) uniquement dans le contrôleur d'acquisition existant, AVANT chaque réception, avec compteur cumulé réel de tous corps et réserves des archives restantes. Enforcer la limite dans la réception elle-même, sans réessai non comptabilisé. Si réception inconnue, compteur non établi, ou destination non privée : BLOCK. verify_archives(paths, received) avant extraction, avec les cinq rôles exacts et chemins fixés par staging, puis source_slice existant pour l'identité de la source. Le digest de l'archive source n'est pas une preuve d'identité amont. Vérifier/exploiter les octets sous la même frontière privée effective, pas de réouverture de chemin mutable par un tiers.

Challenge : le compteur est une entrée du wrapper, pas une preuve réseau ; le code ne fournit pas de quota réseau ni de protection contre root concurrent. Une limite de corps ne mesure pas les en-têtes ou buffers transport ; ne pas assimiler à ingress systemd. La vérification locale n'admet pas le téléchargement, les archives natives, la frontière d'autorité, la taille extraite, le tmpfs ni le runtime. Ne pas importer depuis le scratch UID994 dans un superviseur privilégié. Si M05 possède déjà ce contrôle, REUSE le sien sans duplication. Pas de nouveau registre ni gate. M05 seul titulaire du stage et du build. Réserve racine, plafond tmpfs, isolation, autorité, STOP inchangés.

## Reprise après découverte source Git locale M05 7684236515 (REUSE)

M05 rapporte lecture réelle PID847291 : dépôt local Hermes au commit 750c82d8c6ea29fe0d431cd71d4baef86692eb64, 10/10 objets arbres/blobs au pin, 6743 fichiers et 81518297 B. Pas de rehash intégral ni staging réel. Ne pas télécharger la source codeload si ce stock est effectivement réutilisable. Le plafond de 38057108 B concerne uniquement la variante source réseau, qui n'est plus la voie préférée.

Correction minimale du helper, sans second système : paramètre source_local=True explicite, réservé à la provenance locale prouvée par le wrapper. Il exclut le corps archive source locale du budget réseau, mais maintient le cap individuel de source_slice et les contrôles fichiers/pins. La consommation tmpfs et les octets source Git à vérifier restent distincts. Aucune valeur UNKNOWN n'est convertie en provenance locale, aucun téléchargement source permis dans cette variante. Si la source est copiée directement depuis Git sans archive, le vérificateur de cinq archives n'est pas à utiliser tel quel : conserver les quatre pins dans le wrapper et vérifier les arbres avec le chemin existant, NO_CHANGE_REQUIRED si équivalent.

Code corrigé commit 0dcebf9f377999420e90be74370ee3f74ca8400d blob 8b640c42b89323073eb0c6d96fbe8d8bf190fffc SHA256 1a16127076866d76fb0d2b699e701bb1ac1bec9cb5175ab693b97b16812f833f. Tests commit 1eccbcadf137613c0ce7972e7e0fbf281916e2d3 blob 78a6283d2931d65fb37de461db4939299d6d6832 SHA256 b84ffbf7273113e9c6495b33d568593119773f1867b26dc534e463cb562d9004. Deux blobs distants relus exacts. Conteneur local réel PID525 Python3.13.5, 14/14 unittest OK en 0.020s, TEST_EXIT=0. Quatre nouveaux cas : source locale non facturée au compteur réseau, aucun téléchargement source ni faux reçu local, cap individuel local, origine inconnue refusée. Dix anciens cas repassés dans la suite unique après correction, pas 24 cas nouveaux. Raccord optionnel body_limit(..., source_local=True) et verify_archives(..., source_local=True) uniquement si archive locale effectivement construite et source_slice ensuite. Pas d'archive réelle lue, pas de téléchargement, pas de droit ou commande hôte. Aucun effet sur les conditions de staging/build, M05 reste titulaire.
