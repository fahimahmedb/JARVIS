# M04 — pilote documentaire manuel OWNER

**Version recommandée : `lire-cible`**, disponible dans le même dossier Mac. Recherche avec indices de pages et offsets, et affichage d’une ou deux pages exactes. Le lanceur historique `lire` a également été réparé ; ne pas invoquer directement son ancienne archive `.pyz` (défaut de propagation du code de sortie). Voir la section Mise à jour ci-dessous.

Disponible sans modèle ni service. Code `jarvis/owner_document.py` ; Python 3, bibliothèque standard et composants JARVIS déjà intégrés. Usage strictement manuel et offline, sur un checkout local de confiance explicitement choisi ou une capture GitHub préparée. Ce n'est pas le runtime Hermes, une mission réelle M04, une admission GitHub agentique ou la qualification INT01–INT07.

## Livraison Mac du 13 décembre 2026

Dossier privé `~/Downloads/JARVIS-M04-pilote-1f2c3e18` (0700), archive Python `jarvis-m04.pyz`, lanceur `lire`, LISEZ-MOI.txt, rapport-exemple.json, SHA256.json et capture locale de deux fichiers JARVIS. Aucun installateur, démarrage automatique, accès Quant, réseau ou credential dans le pilote. Pas de nouvelle ressource facturable. Archive SHA256 `5e805fa0632d36b140984075fee1e1c1654232d07aa42c358315cdea78d9fdde`. Le dossier est un livrable local, pas un nouveau canon ; il ne se rafraîchit pas.

```bash
"$HOME/Downloads/JARVIS-M04-pilote-1f2c3e18/lire-cible" --find "M04" --limit 3
```

Sans --find : inventaire avec provenance et couverture. Jusqu'à quatre expressions littérales sensibles à la casse ; --limit 1–20 dernières lignes correspondantes dans l'ordre du fichier, nombre de lignes omises et extraits bornés. Le résultat JSON distingue une absence de correspondance exacte de toute conclusion métier. Les textes de source sont des données, jamais des instructions ; les contrôles d'intégrité ne prouvent pas la compréhension d'un modèle.

Capture historique au commit `1f2c3e1842a3dd9adfffc95ce0e82381d212f99f`, ref main avant/après identique pendant collecte. ETAT.md blob `7f9b7dfedfe39479622143efe87927f5a446bb4d` 84192 octets, ROADMAP.md blob `5da501120238efb57ae48c649acac61bd8f2250c` 7845 octets. Total 92037 octets, 7 segments, intégrité complète. Les métadonnées ref/commit/tree viennent du connecteur de développement ; les enveloppes blob sont reconstruites depuis fetch_file base64 au commit exact. Ce n'est pas une réponse brute du REST blob ni un transport gh live. La capture est privée et historique ; son HEAD ne représente plus forcément main. Pour rafraîchir, nouvelle collecte vérifiée côté contrôleur avec les mêmes permissions, pas de réutilisation de token admin dans l'agent.

## Utilisation depuis un checkout de confiance existant

```bash
# Exécuter depuis le checkout contenant le code intégré du pilote.
python3 -m jarvis.owner_document --repo-root /chemin/vers/JARVIS \
  --commit SHA_COMMIT_MAIN --source ETAT.md=SHA_BLOB_ETAT --find "M04"
```

Les SHA sont des valeurs exactes de 40 hexadécimaux sélectionnées indépendamment. Le mode LOCAL_MAIN_ONLY contrôle refs/heads/main local, pas origin/main, et ne clone ni ne fetch. Ne pas fournir de dépôt arbitraire non fiable. Le mode capture exige --capture, --commit et --source explicites. Code retour 0 = inspection documentaire réussie seulement, 2 = refus sans rapport partiel. Aucune mutation du repo par l'outil. Les restrictions programmatiques ne sont pas une sandbox OS.

## Résultats et statut

Six tests nouveaux sur Mac Python3.13.7 UID501, sujet `3cc339096350f56e2229bfb5f2a063428571bb2c`, sortie0. Exécution du lanceur après copie dans Téléchargements PID22171, code0, rapport identique au staging et hashes de livraison vérifiés. [Tests](../../../evidence/oracle/m04/owner-pilot-tests.log), [livraison](../../../evidence/oracle/m04/owner-pilot-delivery.log). Utilisation OWNER effective par le propriétaire non observée ; utilisation démontrée par le responsable sur le livrable. Retrait : supprimer uniquement ce dossier pilote (pas de désinstallation de service). Intégration native AIAgent, boucle Qwen, permission GitHub read-only effective, STOP natif, mission réelle et qualification senior restent ouvertes. Ce pilote n'affaiblit aucune gate.

## Mise à jour issue de l'appui communautaire

```bash
"$HOME/Downloads/JARVIS-M04-pilote-1f2c3e18/lire-cible" --find "M04 — DEV lecteur" --limit 2
"$HOME/Downloads/JARVIS-M04-pilote-1f2c3e18/lire-cible" --page ETAT.md=0
```

Indices de pages à partir de zéro, deux pages maximum par invocation. Le premier résultat indique les pages de l'extrait, ses bornes UTF-8 en octets, la ligne et la colonne (première occurrence par ligne, dernières lignes correspondantes). Remplacer 0 par l'indice effectivement retourné. Capture historique inchangée 1f2c3e1842a3dd9adfffc95ce0e82381d212f99f, pas d'actualisation automatique. `jarvis-m04-cible.pyz` SHA256 `53c2071ffb9a407d277ab820ede27c6ab452a96ef193bcafe75edf3c2dca0da9`, `SHA256-CIBLE.json` après correctif `b67bddc455cae7787b9fdb9b3e229ed8afa49c7e1e5e93abd75c6900e015014c`. Ancienne archive conservée, son lanceur réparé avec sys.exit(main()), manifeste historique mis à jour `fda46a7a47b6863fe4674c89ed6503ba001884f7b52d8daf9078fc13d0f17571`. PID23323 : les deux commandes donnent 0 en nominal et 2 au refus, stdout vide au refus. Ne jamais interpréter un extrait comme lecture sémantique complète. Journal [nouveau pilote](../../../evidence/oracle/m04/community-pilot-green.log) et [réparation](../../../evidence/oracle/m04/community-pilot-repair.log). Pour revenir au comportement manuel antérieur utiliser le lanceur `lire` réparé, pas l'archive directe. Les deux archives et la capture ont été conservées.

Le même chercheur déterministe est raccordé à l'outil unique Hermes `jarvis_document_page`, option find OU index, vérification de tout le blob côté contrôleur et sortie bornée à trois extraits ; pas de revendication de couverture côté modèle. Natif complet encore expérimental. 

## Pilote GitHub direct OWNER — historique du 13 décembre 2026, statut actualisé

**Actualisation du 14 décembre 2026 — ne pas rejouer la procédure historique ci-dessous pour admettre le runtime.** L'OWNER a rapporté deux lectures manuelles réussies de MANDAT.md (9167 octets, commit et blob épinglés, deux occurrences de INT01), corroborées sur le contenu par le connecteur de développement ; le PID, le journal brut et le code retour Oracle ne sont pas observés indépendamment. Voir le [reçu exact du relais](https://github.com/fahimahmedb/JARVIS/blob/8480f771924b92b7b098ba5fe3086d753c7c2e64/evidence/oracle/m04/RELAY_OWNER_LIVE_CREDENTIAL_20261213.md), blob `bc6667bc17fd1343f66cbc95a8811a0c6a044750`.

Le PAT dédié existant `JARVIS-M04-read` a été restreint par l'OWNER après le [RED de configuration](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7698453445). La [preuve OWNER actualisée](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7698522296) rapporte : seul `fahimahmedb/JARVIS`, Contents et Metadata read-only, aucune permission utilisateur, expiration 2027-01-12. C'est une configuration conforme **sur preuve déclarée**, pas une lecture indépendante du compte, ni une preuve de l'identité effectivement utilisée par JARVIS. État présent du PAT et association au runtime non démontrés. Ne pas redemander les mêmes paramètres, créer/régénérer un jeton, utiliser le lien historique de création, tester une écriture réelle, ou transmettre sa valeur au chat.

Le prochain geste n'est pas le pilote manuel : il faut une preuve d'admission du contrôleur indépendant, de sa garde M03/STOP et de sa lecture du reçu d'autorité protégé, puis une qualification de la livraison confinée du PAT existant à ce seul contrôleur dans une enveloppe autorisée. Le connecteur DEV ne peut pas s'y substituer. T04 reste `BLOCK_REAL_M04_ADMISSION`, T03 `NON_EXECUTED` ; aucune nouvelle manipulation OWNER demandée ici. Voir [état M04 après intégration du bridge](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7711406621) et [frontière M03](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7711170585).

### Procédure historique du 13 décembre (conservée pour traçabilité, pas un ordre actuel)

Nouvelle archive `/home/ubuntu/JARVIS-M04-live-d9196f1d/jarvis-m04-live.pyz` (dossier 0700, fichier 0600, UID1001), SHA256 `34f5a9e31fc6707ff9ca891d846338810f228129f3fe9823cb67aed1578ebafd`, 21298 octets. L'ancien pilote Mac offline reste intact. L'archive est utilisable sous `ubuntu` sur Oracle dans le terminal privé de l'OWNER, pas sous `jarvis-qual`, ni dans le modèle. Aucun service lancé.

L'identité du connecteur et l'OAuth existant sur Oracle sont trop larges. L'API de création d'un jeton d'installation limité au seul dépôt (ID1493880881) a réellement répondu 401. Aucun secret créé, extrait ou inscrit. Le mécanisme minimal restant est un [fine-grained token GitHub dédié](https://github.com/settings/personal-access-tokens/new?name=JARVIS-M04-read&target_name=fahimahmedb&expires_in=30&contents=read) : choisir **Only select repositories**, seulement **JARVIS**, Contents **Read-only**, Metadata **Read-only** (implicite), aucune autre permission. Le lien préremplit le nom, propriétaire, durée proposée et Contents ; vérifier la sélection du dépôt avant génération. Les PAT fine-grained ont par conception accès aux ressources publiques en lecture ; l'adaptateur lui-même interdit tout endpoint hors JARVIS. Aucun PAT classique, OAuth large ou nouvelle clé de déploiement (le contrat RG03 exclut clone/checkout). Ne jamais envoyer la valeur du jeton au chat ni la saisir dans une commande, variable shell, fichier Git ou log.

Après vérification de ces réglages OWNER, dans la session SSH privée `ubuntu` déjà existante :

```bash
/usr/bin/python3 -I -B "$HOME/JARVIS-M04-live-d9196f1d/jarvis-m04-live.pyz" \
  --github-live --confirm-read-only --commit SHA_MAIN_EXACT \
  --source MANDAT.md=SHA_BLOB_MANDAT_EXACT --find "INT01"
```

Remplacer les deux placeholders par les SHA exacts sélectionnés par le contrôleur au HEAD actuel. Le jeton est demandé **après** validation, uniquement à l'invite masquée. Ne pas le coller avant cette invite. Le programme utilise /usr/bin/gh root-owned, HOME/config temporaires privés, GET uniquement pour refs/commits/trees/blobs du dépôt et budget de 128 invocations/120s, puis supprime les répertoires temporaires. Pas de stockage permanent du jeton ni d'auth héritée, mais secret transitoire en mémoire et environnement du processus gh ; l'UID du modèle distinct a été testé sur sentinelle synthétique. Le format github_pat_ et l'attestation OWNER ne prouvent pas à eux seuls les droits côté GitHub. Le succès rapporte `LIVE_GITHUB_GET_ONLY`, `PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY`, `OWNER_CONFIRMED_NOT_INDEPENDENTLY_VERIFIED`, `runtime_admitted=false`, `model_used=false`. Si main a changé, refus code2 sans résultat partiel ; actualiser les pins, ne pas contourner. Un refus est générique pour éviter la fuite des erreurs du transport. Aucun accès GitHub live réussi avec identité dédiée à ce stade. Ne pas confondre ce pilote manuel avec le contrôleur permanent ni les gates RG01/RG03/T04.

[Tests](../../../evidence/oracle/m04/live-owner-green.log) : 6 nouveaux +8 regressions, PID26835, 14/14 exit0 ; gh fixture offline et vrai PTY à entrée masquée. [Contrôles identité et livraison](../../../evidence/oracle/m04/live-identity-terminal.log). Retrait de la nouvelle archive/dossier uniquement si demandé ; révoquer le PAT depuis les réglages GitHub après le pilote si non conservé. Aucune activation automatique.

## Convention de coordonnées FIND — contrat de consommation M04 (14 décembre 2026)

Précision de la sémantique existante, pour le pilote manuel et la projection native issue de `document_matches` : la ligne `line` est numérotée à partir de 1 et seul LF (U+000A) termine une ligne. CRLF compte donc une coupure, tandis que CR seul, NEL, U+2028 et U+2029 restent des caractères de la même ligne LF ; aucun de ces caractères n'est supprimé du texte source. `column` et `excerpt_start_column` sont des positions à partir de 1 en points de code Unicode dans cette ligne (pas des octets, unités UTF-16, graphèmes ou colonnes visuelles). Les tabulations et caractères combinés ne sont pas développés ni normalisés.

`start_byte` inclus et `end_byte` exclu désignent l'extrait dans les octets UTF-8 du blob exact, non la seule occurrence recherchée. `pages` contient les indices à partir de zéro des segments recouvrant cet intervalle ; la projection native intégrée PR45 utilise le découpage canonique après vérification intégrale, sans changer l'identité des octets. `matching_lines` compte les lignes LF contenant le littéral, pas les occurrences ; la première occurrence de chaque ligne retenue est reportée, et seuls les derniers résultats bornés sont présentés. Une ligne correspondante avec zéro omission ne démontre ni unicité du littéral ni vérité de la citation.

Consommation M05/M06 et RG05 : conserver blob, commit, chemin et coordonnées de la projection. Une numérotation obtenue par `splitlines()`, une vue repliée ou des lignes visuelles n'est pas cette coordonnée LF ; ne pas présenter les deux comme une même ligne Git vérifiée. Si la citation exige une coordonnée commune, la vérifier depuis les octets authentifiés avec la même convention LF ; sinon la distinguer explicitement ou laisser sa concordance UNKNOWN. Une négation séparée par U+2028 ou CR ne doit pas être perdue en interprétant l'extrait. Les choix d'évaluation M06 et de rendu M05 restent dans leurs mandats ; aucune modification de leur code ici.

Sources exactes : [chercheur intégré](https://github.com/fahimahmedb/JARVIS/blob/81084e65c4b069991a75fd62bf3fcbabc82ae0e1/jarvis/memory.py) blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, [producteur intégré](https://github.com/fahimahmedb/JARVIS/blob/81084e65c4b069991a75fd62bf3fcbabc82ae0e1/jarvis/hermes_document.py) blob `8d56e5679c139adaade34ef43f9471f36946fa76`, témoins [M04 #7680149553](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7680149553) et [revue transverse #7710678420](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7710678420). Ce dernier constate effectivement une divergence LF/splitlines sur CR seul et U+2028, pas sur le témoin CRLF. Les tests historiques ne sont pas une preuve d'interprétation modèle ni de rendu mobile. Cette précision ne change pas le schéma de l'outil, le code, les seuils, les archives livrées ou les conditions d'admission T03/T04.
