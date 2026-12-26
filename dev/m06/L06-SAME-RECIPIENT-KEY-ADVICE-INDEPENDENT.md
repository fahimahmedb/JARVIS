# M06 – même destinataire cryptographique, deux avis toujours isolés

**PASS DEV de l'isolation du sujet sous clé destinataire commune**, hors de l'épreuve auteur qui utilisait des clés distinctes. [M04 #144 `07ca3e2`](https://github.com/fahimahmedb/JARVIS/pull/144) avec son runtime de réveil `dca6907e75d44fb6187552510922e047c520ae0e` ; sept blobs Git exacts. Deux projets synthétiques dans **le même Store**, mêmes compteurs, deux reçus, et une seule clé publique de destinataire de test pour deux fils correctement signés. Les propriétaires demeurent distincts. Aucune clé réelle ou autorité créée ; privées temporaires supprimées avant exécution. [Terminal exact](evidence/same-recipient-key-advice-independent.synthetic.json), exit 0.

Après retrait des deux miroirs, le bon lecteur obtient le bon conseil, puis la recette substitue séparément trois choses **dans chaque sens** :
1. le fil authentique d'un autre projet signé par **la même clé** → refus `DOCUMENT_APPROVAL_SCOPE_MISMATCH` ;
2. le bon fil, accompagné des compteurs identiques mais de la relecture déjà obtenue pour l'autre reçu → refus `DOCUMENT_RESULT_NOT_AVAILABLE` ;
3. le bon fil et la bonne relecture, mais le compagnon de l'autre projet → compteurs seuls, sans avis croisé.

Après STOP→RESUME d'Alpha, son reçu est relu à l'identique mais son ancien avis ne revient pas. Bêta conserve le sien sous la même clé commune. Deux baux et deux reçus ; aucune remise, pas de modèle, d'Oracle, d'iPhone, de donnée réelle ou de canal.

La copie de travail avait changé d'octets pour le fichier fixture ; vérification arrêtée avant usage. La recette finale l'a remplacé uniquement **dans son montage jetable** par le blob exact `9b59c7e…` de la PR. Le dernier contrôle compte ses reçus dans la transaction existante, pas par une deuxième transaction dans SQLite. Aucun fichier producteur modifié.

**Réfuté si** un fil valide pour l'autre demande procure un avis, si le vrai reçu d'une demande en remplace un autre, ou si STOP→RESUME rafraîchit l'autorité de l'ancien avis. Destinataires M04 pour la provenance métier et M03/M05 pour maintenir la liaison origine/révision/destinataire jusque la remise. Ne démontre pas une remise sur appareil ni une permission réelle.

```sh
python3 -IBS dev/m06/verify_m04_same_recipient_key.py SOURCE_M04_07CA3E2
```
Si une copie locale contient le runtime exact mais une autre version de la fixture, passer en second argument **le fichier fixture exact** de #144 ; son blob est vérifié avant chargement.
