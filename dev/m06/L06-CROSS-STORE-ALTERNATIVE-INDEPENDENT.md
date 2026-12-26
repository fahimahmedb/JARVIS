# M06 – une alternative signée ne reprend pas le contexte d'un autre Store

**PASS DEV de l'isolation du contexte [M03 `a2ca655`](https://github.com/fahimahmedb/JARVIS/blob/a2ca655072fc6307e46538b35296154d9db58a02/dev/m03/DOCUMENT-ALTERNATIVE-CONTINUATION.md)**. Trois blobs Git exacts, deux vrais Stores SQLite synthétiques distincts. A a le **même identifiant déterministe et la même demande** dans les deux copies et a une vraie tentative mise en quarantaine sans reçu ; les origines signées et les identités matérielles du Store diffèrent. B est une **autre** demande portée par sa propre autorisation signée dans le Store cible. [Terminal exact](evidence/cross-store-alternative-independent.synthetic.json), exit 0.

- Contexte authentique A du Store étranger proposé pour B : refus `DOCUMENT_STORE_IDENTITY_MISMATCH`. Contexte dont seul le contrôleur est celui du Store cible, mais qui garde l'autre origine signée : refus `DOCUMENT_ALTERNATIVE_BASIS_CHANGED`. Avant/après dans les deux cas, aucun ajout de tâche, d'événement de lien, de reçu ou de bail ; l'ancienne tentative reste quarantainée.
- Correctement lié au contexte déjà persisté dans **le même Store**, B est admis une fois ; le doublon n'ajoute rien. Le lien garde l'empreinte d'origine cible. Un seul bail B et son seul reçu vérifié ; aucune relecture du contenu ni nouveau bail A dans le banc.
- Le contrôle négatif porte sur le refus d'admission et l'absence de nouvelle écriture/effet. Il ne prouve pas zéro lecture de métadonnée de B pendant la validation de **son propre** ordre signé ; il n'admet aucun B si son ordre n'est pas valable. Même identifiant, même état et même source A ne signifient pas même autorité historique. Ni notification, ni effet sur l'autre Store, ni restauration d'hôte.

**Réfuté si** l'une des deux substitutions ajoute B ou son lien, modifie A, ou crée un reçu attribué à l'autre autorité. Destinataires M03 (lien issu du Store natif courant) et M06 (ne pas déduire d'un contexte intact la reprise d'un effet incertain). Pas de service, modèle, réseau, Oracle ou action Owner.

```sh
python3 -IBS dev/m06/verify_m03_cross_store_alternative.py SOURCE_M03_A2CA655
```
