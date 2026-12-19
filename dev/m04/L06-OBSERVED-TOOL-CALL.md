# L06 : un outil appelé n’est pas un outil déclaré opérationnel

**Sur des dépôts fictifs, les cinq outils ont réellement été appelés par le broker de test JARVIS.** L’un des contrôles de syntaxe retourne « invalide » : c’est bien un appel observé, pas un succès. Sur le service documentaire et une demande réelle du propriétaire, l’usage des cinq outils reste **non établi**.

| Outil | Résultat observé dans le banc du broker |
|---|---|
| `git.manifest` | Le manifeste est retourné. |
| `git.source` | La source déclarée à la révision demandée est retournée. |
| `python.syntax` | Un fichier valide et un fichier invalide sont distingués ; leur code n’est pas exécuté. |
| `task.verify` | Le résultat de la tâche fictive correspond à l’observation attendue. |
| `project.status` | L’état du projet fictif est retourné. |

[Reçu](evidence/l06-broker-tool-use.synthetic.json) : le témoin rapproche l’appel réel et le retour, sans publier les arguments, identifiants, empreintes de requêtes ni résultats bruts. Une note qui décrit le même résultat, un appel réussi à un autre outil et le même outil appelé sur un autre projet ne prouvent pas l’appel demandé. Pas d’appel si le droit préalable manque ; si le droit tombe avant restitution, le banc ne rend rien de cet appel. SQLite et les dépôts fictifs restent intacts.

## Ce que les autres preuves ajoutent, séparément

- [Pilote documentaire Oracle M01](L06-OBSERVED-USE.md) : le vrai worker a lu sept pièces fictives, puis le lecteur a authentifié le reçu. La citation « TEST/FAIL » vient du document ; elle ne décrit pas un appel à `git.source`.
- [Question signée M03](https://github.com/fahimahmedb/JARVIS/blob/9dc8d08944a906439d57ea61a9d8f42ddd449508/dev/m03/SIGNED-SCOPED-QUESTION.md) : le propriétaire fictif nomme `git.source` dans une question et reçoit un avis avec deux citations. Il autorise cette question sous droit, pas le lancement de l’outil.
- Le témoin ci-dessus observe les appels du **broker de test**, pas ceux du worker documentaire. Aucun lien natif n’associe ces appels au reçu de la question signée. Le canari Hermes–Qwen avec outil en mémoire est encore une autre preuve.

**Prochain constat utile, si une mission est expressément admise à cet effet :** pour l’outil effectivement demandé, attester au point où le service l’appelle le nom exact, la demande et la tentative, la portée et la version des sources, et le retour effectif. Ne restituer que le fait autorisé, séparément de son résultat. Ne pas lancer cinq outils ni réexécuter le dossier fictif pour combler cette absence de preuve. Ce banc ne crée ni format d’autorisation, ni instrument production, ni nouvelle exigence pour l’essai iPhone.

Mandat M04 du 17 décembre à 18 h 05. [Dix blobs de la recette existante recalculés](evidence/l06-broker-tool-use-pins.json). Python 3.12.16 : `GIT_CONFIG_NOSYSTEM=1 python3 -BS -m dev.m04.observed_tool_use_fixture` (sortie 0, six appels rapportés et deux témoins non crédités pour la question) ; suite d’origine `python3 -BS -m unittest -q tests.test_tools` (5/5). Consommateurs M03, M05 et M06 au prochain essai natif effectivement admis. Aucun document original, aucun Oracle, modèle, déploiement ou changement de remise.

[Contre-épreuve indépendante M06](https://github.com/fahimahmedb/JARVIS/blob/b4a03b1d528da0c30c9046c7f2be95d97720c172/dev/m06/L06-BROKER-REVISION-ATTRIBUTION.md) : même outil, projet, chemin, contenu et blob Git, mais deux révisions fictives distinctes. Les deux appels effectifs ne valent chacun que pour leur propre requête. Aucun des deux ne permet de créditer l’autre révision malgré les octets identiques.
