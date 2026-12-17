# M05/R07 · décision et preuve native jusqu’à la remise locale

**Résultat DEV :** la restitution ne dépend plus d’un JSON provisionné dans la vue. La même demande est signée à l’entrée, terminée dans le `Store` M03, recalculée par M04, lue par `AuthorizedDocuments.read_result`, puis rendue dans un cadre HTTP standard analysé en mémoire. La vue montre la recommandation, sa limite, la décision attendue, puis la justification autorisée sans exposer de clé, de preuve interne, d’identité, de chemin ou de contenu source.

- Nominal : 7 pièces fictives, **14 recherches**, 7 recherches avec une occurrence, 7 lignes et 14 occurrences. [Témoin autonome M03](https://github.com/fahimahmedb/JARVIS/blob/9e2f85ecac982e4dcc702b8a1df032a89f3ff78f/dev/m03/evidence/authorized-queue-detached.synthetic.json).
- Vrai zéro : 7 pièces, 14 recherches, 0/0/0 attestés par le même lecteur natif. L’affichage conserve les zéros et sa justification. [Témoin indépendant M06](https://github.com/fahimahmedb/JARVIS/blob/bebe76a23015b6d903a01cae6292b9262754a860/dev/m06/NATIVE_DOCUMENT_ZERO_WITNESS.md).
- Autre destinataire, reçu distinct, preuve trop ancienne, révocation, STOP ou STOP→RESUME entre préparation et remise : même vue neutre, aucun chiffre ni ancien résultat divulgué. Essai 7/19/696062 de M03 : [autre sujet, autre reçu](https://github.com/fahimahmedb/JARVIS/blob/a39fd386e36f8fa06389a2995bc360aa34033653/dev/m03/evidence/l06-representative-queue.synthetic.json), ne remplace jamais le témoin 7/14.

## Limite de remise

L’appelant de confiance doit vérifier qui consulte, fournir le grant courant `Grant` sous sa garde de révocation/révision, et associer hors du HTML le reçu attendu à la demande. Le code M05 ne crée ni session, ni rôle, ni route. Sous cette garde, deux connexions au même Store validé sont utilisées : l’une réserve le droit d’écriture SQLite (`BEGIN IMMEDIATE`), l’autre exerce réellement la lecture signée M03. La décision compare le reçu natif, son heure, son projet, filtre les évènements STOP/RESUME applicables et vérifie que la signature et la préparation n’ont pas expiré. Le writer concurrent ne peut pas modifier le Store pendant le dépôt local du cadre. Une reprise ne réutilise jamais l’ancienne préparation. Un dépôt entamé et non acquitté n’est jamais renvoyé automatiquement.

**M03 a relu la frontière côté contrôleur :** aucune admission, reprise ou mutation de file. Réserver SQLite retarde un STOP concurrent pendant la courte section : `emit` doit être strictement borné, local et non bloquant. Il ne doit jamais attendre un socket, Safari, ni un appareil. La garde ne constitue pas un reçu d’arrivée extérieur. Les délais de 30 s de fraîcheur et de 4 s de préparation sont exclusivement des paramètres de la recette ; aucun seuil produit n’est fixé ici.

L’ancien accès Safari authentifié reste acquis ; les anciens tests WebKit macOS ne sont pas rejoués. Aucun endpoint, appareil ou iPhone réel n’a été exercé pour cet incrément. La vérification M01 de la [PR d’infrastructure DEV #133](https://github.com/fahimahmedb/JARVIS/pull/133) confirme que la présence de l’hôte et le paquet historique ne constituent pas une route de ce nouveau reçu. Quand on retire le seul droit de consultation et que l’écran devient neutre, une tâche ordinaire continue et se termine dans le même Store de test. STOP global, lui, masque la lecture sans effacer le reçu. Aucun C2, STOP réel, droit, système distant, Quant-Trade ni coût modifié. La prochaine dépendance unique pour le consommateur M01/R07 est une **route de test privée déjà admise**, dont l’implémentation atteste le raccord à l’autorité courante du lecteur et à la remise non rejouable ; alors seulement ouvrir l’URL vérifiée sur l’iPhone. Le téléphone indisponible ne doit pas suspendre la file.

## Rejouer sans réseau

Depuis une copie DEV qui détient déjà les objets Git, avec Python standard, Git et OpenSSL Ed25519. Aucun clone/fetch ni processus réseau n'est lancé par le test. la branche `dot/m05-r07-native-readback-20261217` désigne la révision de la recette :

```sh
work=$(mktemp -d)
git archive d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e \
  jarvis/__main__.py \
  jarvis/__init__.py \
  jarvis/authorized_document_reader.py \
  jarvis/authorized_documents.py \
  jarvis/core.py \
  jarvis/daemon.py \
  jarvis/memory.py \
  jarvis/model.py \
  jarvis/supervisor.py \
  dev/m01/document_ed25519.py \
  dev/m04/git_document_fixture.py \
  tests/test_m03_authorized_documents.py | tar -xf - -C "$work"
git archive dot/m05-r07-native-readback-20261217 \
  dev/m05/lease-readback/native_release.py \
  dev/m05/lease-readback/test_native_release.py \
  dev/m05/lease-readback/render_lease_document_check.py \
  dev/m05/mobile_readback_response.py | tar -xf - -C "$work"
(cd "$work" && PYTHONDONTWRITEBYTECODE=1 python3 -B dev/m05/lease-readback/test_native_release.py)
```

Ne pas installer ni fusionner automatiquement. Le code moteur n’est pas recopié ni modifié par cette branche.

## Dernier candidat : même chemin jusqu'au cadre local

Le [stock fictif exact M04 via M03, 7/19/696 062 octets](https://github.com/fahimahmedb/JARVIS/blob/dd6fbc170e564190e78615f680379a0e7e8ad3f0/dev/m03/evidence/l06-representative-queue.synthetic.json) passe maintenant par **le contrôleur natif et la remise M05**, pas uniquement par une vue rechargée : travailleur détaché après disparition du producteur et des clés de test, relecture signée de son reçu SQLite, puis cinq compteurs `7,19,2,2,2` et révocation après préparation. Le même Store reste inchangé pendant la consultation ; le banc met le cadre local en mémoire, n’ouvre pas de connexion. Il ne faut pas substituer au nominal exact le 7/19/10 lignes/17 occurrences de la variante géométrique, ni le 7/14 du témoin précédent. M06 a reproduit indépendamment les 11 premiers cas, vérifié l’absence d’identifiants dans les vues et refusé les permutations des reçus et attentes.

Les 11 cas de régression et le cas stock exact ont été exécutés dans une deuxième arborescence DEV. À partir du même dépôt (objets préalablement disponibles), la recette de ce dernier utilise strictement ces fichiers :

```sh
work=$(mktemp -d)
git archive dd6fbc170e564190e78615f680379a0e7e8ad3f0 \
  jarvis/__main__.py \
  jarvis/__init__.py \
  jarvis/authorized_document_reader.py \
  jarvis/authorized_documents.py \
  jarvis/core.py \
  jarvis/daemon.py \
  jarvis/memory.py \
  jarvis/model.py \
  jarvis/supervisor.py \
  dev/m01/document_ed25519.py \
  dev/m04/git_document_fixture.py \
  tests/test_m03_authorized_documents.py \
  jarvis/m04_dossier.py \
  dev/m04/l06_representative_fixture.py \
  jarvis/m04_plan.py \
  dev/m04/run_dossier.py \
  dev/m04/owner_scenario.py \
  jarvis/m04_comparison.py \
  jarvis/m04_findings.py \
  jarvis/owner_document.py \
  jarvis/github_document.py \
  jarvis/m04_mission.py \
  jarvis/hermes_document.py \
  dev/m04/plans/L06-capture-f4c015a.json | tar -xf - -C "$work"
git archive dot/m05-r07-native-readback-20261217 \
  dev/m05/lease-readback/native_release.py \
  dev/m05/lease-readback/test_native_release.py \
  dev/m05/lease-readback/test_exact_stock_release.py \
  dev/m05/lease-readback/render_lease_document_check.py \
  dev/m05/mobile_readback_response.py | tar -xf - -C "$work"
(cd "$work" && PYTHONDONTWRITEBYTECODE=1 python3 -B dev/m05/lease-readback/test_exact_stock_release.py)
```
