# M04 · recette du premier avis utile : git.source

**Question métier :** Que démontrent les pièces sur `git.source`, qu'est-ce qui reste inconnu et quel est le prochain geste utile ? Ce premier incrément ne couvre **qu'un outil par question signée**. Il ne rend pas les cinq opérations L06/F14 admissibles, ne relance aucun ancien essai, et ne déclenche pas l'action qu'il conseille. [Mandat M04](https://github.com/fahimahmedb/JARVIS/blob/9f200a97bd3ec0813edf5fa119296fa4509384fb/docs/JARVIS-Realignement-Agents-2026-12-17.md#m04) · [critères BA B2/B6](https://github.com/fahimahmedb/JARVIS/blob/9f200a97bd3ec0813edf5fa119296fa4509384fb/docs/oracle/m04/BA_PREPARATION.md).

## Résultat de la recette DEV

Six dossiers fictifs, mêmes **7 pièces, 19 recherches, 2 lignes, 2 occurrences**. Un vrai reçu signé par dossier, une tentative, et une question authentifiée sur `git.source`. Les fichiers d'entrée sont retirés avant la consultation. La [carte d'essai](first_business_result_preview.py) reçoit la projection vérifiée existante : elle n'ouvre aucune pièce, ne s'installe dans aucun service et ne délivre aucun droit. Les repères J1/J2 de l'exemple sont locaux à la carte ; aucune URL ni origine privée n'est publiée dans le reçu.

| Observation décrite par les pièces | Décision attendue et observée dans la carte |
|---|---|
| Exigence seulement, aucun TEST | Chercher un reçu de test ; le plan ne prouve pas qu'il a eu lieu. |
| Un PASS archivé | Proposer de vérifier un appel dans une demande séparément admise ; l'usage reste inconnu. |
| Une copie du PASS, même archive | Exactement la même carte et une seule justification ; aucun crédit supplémentaire. |
| Un FAIL archivé | Examiner version, conditions et cause de cet échec, sans prétendre qu'il est actuel. |
| Des constats opposés avec des identités d'archive distinctes | Vérifier si les tests sont comparables avant toute conclusion. |
| Les mêmes constats opposés sous une identité d'exécution ambiguë | Vérifier d'abord à quelle exécution appartient chaque mention ; ne pas compter deux exécutions. |

**Exemple restitué pour une contradiction :** « Les résultats archivés sur git.source se contredisent : un test positif et un négatif. » J1 = TEST négatif, J2 = TEST positif. « Vérifier si les deux résultats concernent la même version et les mêmes conditions. Si cela reste inconnu, ne pas conclure. » L'usage réel et la disponibilité restent inconnus. La mention explicite « dossier fictif » interdit toute confusion avec la recette réelle.

**Refus vérifiés :** mauvais reçu, question absente, autorité retirée ou transaction fermée ne laissent **aucun avis** ; une carte prétendant prouver l'usage ou omettant la contre-preuve est refusée. Le reçu reste vérifiable sous le bon droit. Les compteurs seuls ne déterminent aucun de ces cinq gestes métier.

[Critères des cinq premiers cas, figés avant essai](https://github.com/fahimahmedb/JARVIS/blob/baf8d571159f83f0520a9b8c69be79333136d276/dev/m04/evidence/first-business-result-acceptance.freeze.json) · [extension identité, figée séparément](https://github.com/fahimahmedb/JARVIS/blob/742c9ecf2a9746eddc279a69a794832f3dd9806b/dev/m04/evidence/first-business-identity-acceptance.freeze.json) · [terminal, exemples et pins exacts](https://github.com/fahimahmedb/JARVIS/blob/1fdfe083cc74d07dec71c956a60b9591a4868d59/dev/m04/evidence/first-business-result-acceptance.synthetic.json). La première version de la carte ne savait pas expliquer l'identité ambiguë : la contre-épreuve n'a donné aucune carte (exit 1). Après correction, ce cas aboutit à l'abstention motivée et les cinq critères antérieurs restent verts. Python 3.12.16, socle natif M03 `453fdbc`, sorties 0 :
```sh
GIT_CONFIG_NOSYSTEM=1 python3 -BS -m dev.m04.first_business_result_acceptance_fixture
GIT_CONFIG_NOSYSTEM=1 python3 -BS -m dev.m04.first_business_result_acceptance_fixture --identity
```


**Renvois vérifiables en DEV :** la [recette du reviewer](https://github.com/fahimahmedb/JARVIS/blob/43e746148ca2905277458dd6a1ee25af02001fce/dev/m04/evidence/first-business-review-refs.synthetic.json) résout séparément J1 (FAIL) et J2 (PASS) après une nouvelle vérification de la même question signée. Une seconde admission produit la même carte et le même reçu déterministe ; elle n'accepte pas la base privée de la première. Pas de résolution hors transaction, après retrait du droit ou sans question. Commande `GIT_CONFIG_NOSYSTEM=1 python3 -BS -m dev.m04.first_business_review_refs_fixture`, sortie 0. Ce n'est pas une preuve de clic sur iPhone, ni l'acceptation d'un résultat réel.

## Ce qui fera foi pour la première recette réelle, pas encore demandée

1. **Avant l'exécution :** le contrôleur vérifie une admission séparée sur le dépôt JARVIS, un commit, les pièces strictement nécessaires, l'identité réellement limitée à la lecture et le bon destinataire. Une preuve historique ou le stock fictif `7290…` ne confère pas cette admission.
2. **Conformité par revue indépendante :** mêmes preuves et même sujet jusqu'au rendu ; toute affirmation matérielle porte un renvoi résoluble sous droit ; la réserve, une contre-preuve éventuelle et un seul geste sont lisibles ; aucune autorité ne vient de la réponse, et tout écart critique bloque. Les six cas DEV sont une preuve d'auteur, pas cette revue du résultat réel.
3. **Utilité par le destinataire, séparée de la conformité :** lui demander « Qu'est-ce qui est établi, et quel est le prochain geste justifié ? » Si l'avis lui permet de répondre aux deux à partir de la carte et de retrouver la justification, il peut accepter le résultat ; sinon consigner le motif et corriger le même type de restitution. Un PASS du format, un affichage sur iPhone ou une note de modèle ne suffisent pas.

Aucun modèle, nouvelle lecture réelle, publication produit, changement M05, déploiement ou fusion. La recette est réutilisable en DEV ; ne pas solliciter de geste Owner avant le périmètre et le canal réellement disponibles.
