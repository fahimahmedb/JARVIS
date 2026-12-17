# Répondre à la question sur git.source sans se prononcer sur git.manifest

**Résultat du banc :** l’avis ciblé reste justifié par les deux tests consignés concernant `git.source`, même si l’identité du journal de `git.manifest` est incertaine. La vue globale ancienne, qui ne reçoit pas de question ciblée, n’affiche plus que les compteurs. Elle n’émet pas de faux avis, mais ne permet pas de répondre à cette question précise.

| Même gabarit fictif, 7 pièces, 19 recherches, 3 termes, 3 lignes, 3 occurrences | Réponse ciblée sous droit | Vue globale M05 |
|---|---|---|
| Résultat positif et négatif sur `git.source` | Suspendre la conclusion ; réconcilier les deux constats, tous deux vérifiés | Les deux constats sont visibles |
| Mêmes constats sur `git.source` ; deux mentions opposées attribuées à une seule identité pour `git.manifest` | Même conclusion sur `git.source` ; abstention distincte sur l’identité documentaire de `git.manifest` | Avis indisponible, compteurs seuls |

Une ligne ajoutée décale le renvoi au résultat positif dans la nouvelle demande : l’expérience compare le fait résolu, pas le numéro de ligne de l’ancien reçu. [Reçu du test](evidence/l06-mixed-subject-citation.synthetic.json) ; le [même moteur de décision M02](https://github.com/fahimahmedb/JARVIS/blob/369a18316ec1eea7b6897d70bc4342e8f7651740/dev/m02/authorized_closed_advice.py) contrôle des faits de la lecture signée, pas un ancien texte de modèle.

**Plus petit raccord utile si une demande admise a une cible explicite :** que l’appelant de confiance associe la cible admise au même reçu et à son droit courant, puis demande une projection limitée à cette cible. Aucun choix fourni par le navigateur, aucun outil lancé pour voter, aucune recommandation sur les autres lignes. Conserver l’abstention pour une demande générale si l’incertitude ne peut pas être explicitée. Aucune modification du reçu iPhone convenu, de son paquet, de son interface ou de la route.

**Recette exécutée** contre M04 `ad446375` (cartes et autorité), M03 [`7663408`](https://github.com/fahimahmedb/JARVIS/blob/7663408aa4e011efa1aab95f09d136c6304c309c/jarvis/authorized_advice_wake.py) et la [projection M05](https://github.com/fahimahmedb/JARVIS/blob/91151350b37b713eacd14fbbbcde68ae4c848123/dev/m05/lease-readback/documentary_advice_view.py) (même blob `454c55f` à `b127269`, `91151350` et `ce2e186`). `python3 -B -m dev.m04.mixed_subject_citation_fixture` sur [l’assemblage de la recette textuelle M04](evidence/textual-archive-identity-pins.json), avec `dev/m02/authorized_closed_advice.py` ci-dessus et Python 3.14.9 : sortie 0, un réveil natif, un bail et un reçu signé distinct par cas. Checkouts fictifs supprimés avant remise, aucune action du modèle, aucune nouvelle lecture après retrait de la fixture. Consommateurs : M05 pour la future vue ciblée, M02 sans changement, M06 si une validation indépendante devient nécessaire. Ce résultat limité ne retarde ni ne qualifie l’essai sur appareil.

## Candidat de correction, sans modifier la remise en cours

[`for_admitted_tool`](scoped_documentary_advice.py) projette **un seul** outil en réutilisant la vérification des faits déjà liée au reçu signé. L’appelant serveur doit déjà disposer d’une question explicitement admise sur cet outil, liée au même identifiant de tâche et au même reçu ; il ne suffit pas de nommer l’outil dans le navigateur, le texte du modèle ou les mots recherchés. Le wire M03 actuel ne porte pas cette cible : le banc reproduit cette admission en DEV, aucun branchement automatique n’est créé.

- `git.source` : les deux résultats consignés continuent de justifier la suspension de la conclusion.
- `git.manifest` : les deux mentions opposées imposent de vérifier l’identité du journal, sans compter deux essais distincts. Les trois autres outils gardent leurs propres preuves.
- Un test positif ou négatif reste un test archivé ; une spécification sans test ne prouve rien de plus. **Usage sur une demande réelle et disponibilité actuelle restent non établis**. Le [pilote ARM](L06-OBSERVED-USE.md) a exécuté le lecteur de documents, pas un dispatch de ces cinq outils.
- Un reçu étranger à chiffres égaux, une citation de l’autre outil, une question transmise comme JSON, une autorité retirée, un ancien cadre de lecture et un ancien avis après STOP→RESUME ne donnent aucun nouvel avis. Les repères structurés sont pour le serveur, pas des chemins ni des identités à afficher.

[Deux exécutions, six cas chacune, mêmes résultats](evidence/l06-scoped-documentary-advice.synthetic.json) contre le pin initial M03 et [son lecteur avec version de règle](https://github.com/fahimahmedb/JARVIS/blob/bb3f2600e96a3c559c7529cd4c91c6c143e64de9/dev/m03/TEXTUAL-POLICY-LINEAGE.md). La version M03 avec lignée refuse en particulier de remettre un avis si le lecteur n’est pas configuré pour cette règle. Reproduire sur la copie DEV précédente avec `python3 -B -m dev.m04.scoped_documentary_advice_fixture` ; sur la copie avec les trois blobs M03 épinglés dans le reçu, ajouter `--m03-textual-lineage`. Cadre M04 du 17 décembre à 18 h 05 ; réutilisation attendue par M03/M05 uniquement lorsqu’une demande à cible explicite existe. Aucun travail réel du modèle, route, pièce originale ni modification du témoin iPhone.

## Après sortie du worker : même question, bonne audience et droit du destinataire encore valide

[Régression au pin M03 `c716ec1`](evidence/l06-scoped-documentary-restart.synthetic.json) : un vrai worker fictif termine et son dépôt Git est retiré. Quatre nouveaux processus de lecture reçoivent chacun une enveloppe Ed25519 de test, sans relancer le worker. Sur horloge contrôlée, l’autorisation du producteur est expirée dès le premier essai.

| Lecture indépendante | Résultat |
|---|---|
| Audience initiale, nouvelle signature destinataire valable, même question admise dans le banc | Même reçu, avis `git.source` et ses deux citations. |
| Une signature valable pour une autre audience de service | Ni reçu ni avis. |
| Signature destinataire expirée, même audience | Ni reçu ni avis. |
| Audience et signature valables, aucune question admise pour ce reçu dans le banc | Même reçu, mais pas de projection ciblée. |

Un seul bail, SQLite et compagnon inchangés. Cette continuité ne prouve ni usage réel d’un outil, ni disponibilité, ni fermeture de la route iPhone. La question est fixée en mémoire de banc par l’empreinte au moment de l’admission fictive ; ce n’est pas un nouveau champ du contrat signé M03. La future entrée devra fournir sa propre autorisation de question, sans assimiler le droit de relire aux droits de produire ou de décider.

`python3 -B -m dev.m04.scoped_documentary_restart` (Python 3.14.9, [assemblage](evidence/l06-scoped-documentary-restart-pins.json)). Consommateur suivant : M03/M05 quand une demande effectivement ciblée sera disponible ; pas de changement à la remise iPhone en cours.

## Un extrait partiel n’est pas une deuxième justification nécessaire

Avec un extrait retitré qui répète `git.source PASS`, la sortie existante vérifie correctement **deux mentions**, mais ne sait pas si elles viennent d’une même exécution. La [vue courte facultative](concise_scoped_test_advice.py) fournit une seule citation vérifiée par fait de même catégorie et de même résultat, juste pour expliquer l’avis ciblé. Elle ne modifie ni les archives, ni les vérifications, ni le nombre de preuves utilisé par le lecteur signé. Rien ne laisse entendre qu’une deuxième exécution a été établie.

[Cinq cas exécutés](evidence/l06-concise-scoped-test.synthetic.json) :

- Même résultat positif dans le journal et un extrait retitré : **2 mentions → 1 renvoi** ; même avis, même renvoi que le nominal.
- Même extrait et un nouveau résultat sur `python.syntax` : la question sur `git.source` garde seulement son propre constat.
- PASS et FAIL sur `git.source` : deux renvois conservés. Une identité incertaine exige de vérifier le journal ; des résultats contradictoires exigent de les réconcilier.

Le garde est revérifié en fin de projection ; un cadre révoqué ou fermé ne remet rien. Un vrai test documentaire n’est pas assimilé à un appel d’outil ou à une mise en service. Le [contrat M03 de question signée](https://github.com/fahimahmedb/JARVIS/blob/9dc8d08944a906439d57ea61a9d8f42ddd449508/dev/m03/SIGNED-SCOPED-QUESTION.md) et les deux blobs qu’il appelle restent inchangés. Cette présentation séparée n’est pas branchée à M05.

`python3 -B -m dev.m04.concise_scoped_test_fixture` (Python 3.14.9, [assemblage](evidence/textual-archive-identity-pins.json), M04 `1634e443`, M03 `7663408`, vue M05 `b127269`). Un bail par dossier fictif, sources retirées avant la relecture. Le gain est la lisibilité, pas une baisse du nombre de lectures de preuve. Consommateur possible : M05 si une vraie demande nomme un outil ; aucun changement à l’essai sur appareil.

## Une vraie citation peut ne pas justifier cette réponse

[Témoin M04 sur la question signée M03 `453fdbc` et le consommateur exact M02](evidence/l06-signed-question-provenance.synthetic.json). Dans un seul dossier fictif, le propriétaire signe deux questions distinctes. Les mentions sur `git.source` et `git.manifest` sont réellement accessibles dans leurs vues autorisées ; les deux lignes du journal sont voisines. Un conseil sur `git.source` n’est retenu que s’il cite le résultat positif **et** le négatif de ce même outil.

- Un test de `git.manifest` existe et est restitué pour cet outil, mais ne justifie pas le conseil sur `git.source`.
- L’exigence `PLAN` de `git.source` existe aussi, mais ne remplace pas son résultat `TEST`.
- Se limiter au résultat positif, en retirant la contre-preuve pourtant accessible, ne justifie pas le conseil.

Dans les trois cas, aucun avis de remplacement. Le conseil qui cite les deux bons résultats est retenu sans droit d’exécution. `python3 -B -m dev.m04.signed_question_provenance_fixture` (Python 3.14.9, code M03/M02 exact et [fixtures existantes](evidence/l06-scoped-documentary-restart-pins.json)) : sortie 0, un bail, même reçu et SQLite intacte, reprise sous un verrou neuf après **37 s simulées**. Pas de modèle ni de sortie VITRAIL, pièce réelle ou changement de remise. Consommateurs M02 et M03 : cette preuve exerce le sens du renvoi, pas un deuxième raccord.
