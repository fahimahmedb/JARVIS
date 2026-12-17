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
