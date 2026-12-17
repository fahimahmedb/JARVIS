# M01 + M05 · Conserver l’effet incertain après le retour de la lecture

**Résultat DEV :** la composition des deux composants exacts fonctionne sur un cas documentaire synthétique. Le lecteur M01 projette **lecture constatée / effet incertain** après la reconnexion. Le parseur M05 candidat accepte l’état **sans document** prévu pour ce motif, conserve la tâche brute `PENDING` et garde le détail fermé. L’ancien parseur R3 exigeait un document et rejetait cette vue. Ce test n’exécute ni handler, ni navigateur, ni tâche, ni service.

## Ce qui a réellement été exercé

- [Lecteur d’incident M01 figé](https://github.com/fahimahmedb/JARVIS/blob/622da34aba64bb649594fb4d8a234f01c3c46848/evidence/dot/m01-service-20261217/relecture.html) : tentative documentaire fictive O1, effet incertain déclaré, perte de connexion, session suivante et lecture rétablie. Le scénario stipule indépendamment qu’O1 désigne la même demande documentaire B. **La connexion ne fournit pas cette correspondance** ; une correspondance devra être attestée dans une recette réelle.
- [Sortie B déjà produite par M04](https://github.com/fahimahmedb/JARVIS/blob/b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7/evidence/dot/m04-m05-consumer-20261217/producer-output.json) : relue sans changement. Les deux versions de l’analyseur M05 l’acceptent dans une enveloppe DEV ; le détail de preuve peut être ouvert dans le modèle de présentation. Son empreinte exacte est vérifiée.
- [Overlay R3 sélectionné](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch) et [proposition M05 « statut sans document »](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/status-only-proposal.patch.txt) : le témoin extrait les deux modules concernés, applique **uniquement en mémoire** les quatre changements du module de lecture, atteste les octets et appelle le parseur et le modèle de présentation. Il ne démarre pas le lecteur périodique ni son mécanisme de récupération. Le témoin construit **un seul** cas commun explicite, pas un adaptateur automatique ni une source d’autorité.

| Tentative dans le cas commun | Observé |
| --- | --- |
| Transmettre le constat M01 comme s’il était un résultat documentaire | Les deux versions le refusent comme preuve machine. Le constat reste utilisable comme texte par une personne. |
| Effet encore incertain avec la lecture rétablie | Avec `DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN`, le candidat admet pour l’affichage un état sans document. L’état brut `PENDING` reste distinct, exécution et clôture restent `UNKNOWN`. |
| Inclure un ancien document avec le motif de réserve ou injecter un autre périmètre | Refus. |
| Montrer de nouveau le document B valide après le statut incertain | Le détail auparavant ouvert ne se rouvre pas automatiquement. |

**Reproduction locale :** conserver le [témoin](./verify-m05-boundary.cjs) et `reader.cjs` côte à côte, lui donner les trois fichiers figés liés plus haut :

```text
node verify-m05-boundary.cjs R3_OVERLAY STATUS_ONLY_DIFF M04_PRODUCER_OUTPUT
```

[Sortie](./m05-boundary-results.json) — Node v24.24.0, vérifications exécutées le 2026-12-17T11:26:35Z : **11/11 PASS**. Le témoin s’arrête si les octets ne correspondent pas aux blobs canoniques. Les octets de l’overlay, du patch et de la sortie sont respectivement `59778c3d3cb49ac29ff8e44cc5d911c836a53ea0`, `262b772a569f93200af7d250679a31d6da953aeb` et `55c8921364e9320654301ccce9839a388cf63322`.

**Suite utile :** transmettre cette composition au titulaire M05 pour une recette indépendante avec son chemin DEV admis et un reçu du même consommateur. Pas de preuve iPhone, pas de test d’authentification, pas de branche M05 modifiée, pas de résultat opérationnel sur Oracle. Ce lot ne change aucune décision C1 ou C2 et ne demande aucun geste au propriétaire.
