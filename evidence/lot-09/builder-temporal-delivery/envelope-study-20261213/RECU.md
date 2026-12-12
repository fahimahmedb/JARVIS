# Passation Builder au propriétaire — étude enveloppe L09A

**STUDY_ONLY_NOT_ADMITTED / READY_FOR_OWNER_REVIEW**

Périmètre autorisé : préparation concrète, copie d'étude exclusivement. Canon d'entrée `69821ac3848192a64a4ccd1664351893af666de3`, canon final lu `ee843909a6bb2ca5ffccd8ef9bcbe66770f4c80c`, ETAT final `e07072931bfe0929b78e751e3f93e0e1a2e678d4`. Le nouveau canon conserve la condition d'enveloppe compatible et admise avant les trois méthodes et le gate distinct HTTP. Le chantier Oracle a enregistré l'acquisition puis la préparation statique 2/2 ; exécution native et isolation encore à admettre. Aucun travail Oracle de ce rôle.

## Livrable

- `01_CRITERES.md` : cadrage/besoins et SFD d'étude, figés avant construction ; SHA256 `951fe6ecc6703f8ee395775534cbefbb9760f3be4af45d1e18bb490956b59ab7`.
- `L11A-reference.sb.txt` : copie du PROFILE historique exact après suppression de son retour initial, longueur 529 octets, SHA256 `250f05fe5143034952b7522428a17dd7754e3098cd8f225afcd226cdc082c9ae`. Provenance vérifiée directement sur blob `fcb96e730b87c0346f72b09ec58bf1193e2b31bc` au HEAD d'entrée.
- `L09A-candidat.sb.study` : 591 octets, SHA256 `bff7c9ce62e9cc4ed5988f93aebebe26d82c27d79b7ca64493772f1c895c626b`, deux règles supplémentaires (deny network*, file-write-data sur littéral /dev/null). Proposition de portée minimale, non interprétée par macOS, pas d'autorisation de l'utiliser. Le profil actif reste distinct, inchangé. `DELTA.diff` donne les deux lignes exactes.
- `02_MODE_EMPLOI.md` : préconditions, frontière, séquence G0-G5, commandes exactes des trois méthodes à exécuter seulement après admission, supervision et rollback. `03_CANARIES.md` : huit discriminants prévus, y compris vrai périphérique, Git, processus détaché synthétique, refus filesystem et réseau. Aucun canari exécuté ici. `04_RECU_ADMISSION_MODELE.md` : modèle vierge. `REPRISE.json` : identités, trois méthodes et blocages, aucune admission vraie.
- `verify_study.py` : vérificateur de données d'étude uniquement, sans subprocess, socket, import JARVIS ou sandbox-exec. `STATIC_CHECK.log` : sortie réelle. `SOURCE_CHECK.log` : compte rendu ciblé des observations du connecteur GitHub.

## Vérification réellement exécutée

Dans le conteneur de calcul du chat classique, Python 3.13.5, commande `python3 -B verify_study.py`, exit 0. Comparaison exacte référence + deux lignes, identités/état d'étude et 3/3 sélecteurs ; 11/11 mutations de données synthétiques rejetées (réseau permis, suppression deny default, périphériques/écriture élargis, exception supprimée, référence modifiée, méthode ajoutée, admission ou runtime inventé, mauvais commit, BLOCK supprimé). Contrôle complémentaire sur sources GitHub exactes : PROFILE extrait identique, 3/3 filtres uniques dans les deux fichiers (2 et 6 méthodes respectivement). Aucun import des tests ni exécution du produit. Ces mutations sont des vérifications statiques, pas des refus OS. Aucune compilation Seatbelt, aucun test de compatibilité native, aucune fixture réseau lancée, aucune nouvelle preuve de permission. L'assemblage et ses 54 résultats antérieurs n'ont pas été réaudités ni rejoués.

## Décision

Étude terminée, passation privée au propriétaire par pièce du chat ; aucune nouvelle écriture distante et aucune intégration main/ETAT, mutation Mac ou Oracle, installation, service, changement de mode/droits/budget. Aucun coût supplémentaire engagé. BLOCK_LOCAL_REGRESSION_DEVNULL, BLOCK_TEST_NETWORK_ISOLATION et NO_ADMITTED_COMPATIBLE_ENVELOPE_IDENTIFIED maintenus. Compatibilité de la proposition UNKNOWN : le vrai Git peut nécessiter des chemins non admis, la règle data-write peut ne pas suffire pour O_RDWR, les capacités IPC/metadata héritées et le superviseur de descendants restent à qualifier. Aucun élargissement automatique. Le profil d'étude ne constitue pas une sandbox qualifiée.

Prochain geste : propriétaire examine le delta et les critères G1, décide d'une autorisation distincte des seuls canaris synthétiques avec enveloppe et permissions techniques effectives. Si et seulement si les résultats sont admis, décision distincte sur trois méthodes exactes ; HTTP/iPhone hors présente étude. Le statut de roadmap L09 reste PARTIEL, avec préparation de l'enveloppe prête à revue ; pas de nouveau PASS runtime, pas de 57/57. Conserver l'artefact, ne pas charger le profil tant que l'admission manque.
