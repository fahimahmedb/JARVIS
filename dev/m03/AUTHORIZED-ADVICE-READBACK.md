# M03 DEV : avis M04 V2 relu après le processus initial

Mandat M03 consulté sur main, blob `8892008c24d335f1de054f56235dbee350e92921`
du réalignement JARVIS. Le [reçu nominal f056/dd6](evidence/l06-representative-queue.synthetic.json),
la file unique, les limites de taille, les baux et l'autorité signée sont
inchangés. Le [banc M02 signé](https://github.com/fahimahmedb/JARVIS/blob/f657d36a9c42d739331357e562a88b0fae5f0425/dev/m02/L06-SIGNED-NATIVE-DECISION.md)
puis la [reprise M04/M02](https://github.com/fahimahmedb/JARVIS/blob/5114d18b001045bcbd17c2a1f5afc7cb1341aa66/evidence/dot/m02-l06-native-20261217/recovered-direct.json)
ont déjà prouvé le checkpoint privé et la décision bornée. Ici, c'est
**le nouveau point de consommation serveur** qui recroise ce checkpoint
avec le reçu natif d'une vraie tentative; pas un nouveau mécanisme de
stockage. Le sélecteur de citation est le `recover_session` [M04 exact](https://github.com/fahimahmedb/JARVIS/blob/0e976bdc2f500710ff7e299ac2d656acb5b62c27/dev/m04/bound_advice_checkpoint.py), limité ici à l'époque de la transaction du Store.

## Contrat et consommateur M05

Sous le verrou d'autorité du transport **et** `with fence_store.tx():` :

    live = controller.read_result(view_store, grant.signed_read)
    r = advice_for_current(controller, view_store, fence_store,
        signed_read=grant.signed_read, current_readback=live,
        checkpoint_dir=trusted_private_checkpoint_dir, may_release=current_authority)

Le `view_store` et le `fence_store` sont deux connexions au même fichier
SQLite épinglé, comme dans la garde de remise M05. Le module ne prend
**aucune seconde transaction d'écriture**. À chaque relecture, il recroise
le résultat signé avec la ligne native et dérive du reçu les identités de
tâche, de bail, d'observation, de tentative et de génération. Le seul pin
du compagnon provient du `controller-pins` privé émis par M04 après le
contrôle natif ; jamais du navigateur, du checkpoint présenté ou des
compteurs. Ses autres champs doivent correspondre à la ligne native.
Les deux petits fichiers privés sont en lecture seule pour ce consommateur.
Un processus qui peut écrire sous la même identité que le producteur
reste hors du modèle de confiance de ce banc : ce n'est pas un registre
d'autorité de production.

- `BOUND_M04_ADVICE` : `r.readback` est le reçu de lecture intact,
  `r.advice` la projection M04 V2 expurgée et `r.version` un pin **interne**
  destiné au comparateur M05, jamais sérialisé vers le navigateur. Est
  également disponible `r.resolve(source,line)` : vérifie de nouveau le
  droit courant, renvoie uniquement un repère de la même vue, et échoue
  dès que le fence qui l'a délivré se termine même si un autre s'ouvre.
- `COUNT_ONLY` : checkpoint absent/tronqué, étranger ou non privé ; le
  résultat numérique reste consultable au titre de **sa propre lecture**,
  pas comme une recommandation. `advice`, `resolve` et `version` valent
  tous `None`. Ce n'est pas un avis négatif.
- Destinataire non courant, signature expirée ou STOP courant : refus,
  **y compris du comptage**. Après RESUME, si un STOP/RESUME global ou du
  projet est plus récent que le reçu, les faits historiques peuvent être
  relus mais l'ancien avis reste indisponible : aucune époque du jugement
  n'a été réadmise. Le STOP d'un autre projet ne révoque pas ce sujet. La
  garde de remise M05 garde la responsabilité
  de l'émission unique locale, du STOP entre préparation et remise, et
  de ne pas réessayer après une remise incertaine.

## Recette et limite

    python3 -B -m unittest -v tests.test_m03_authorized_advice_readback

Deux jeux M04 fictifs à compteurs identiques **7/19/3** sont prêts, leur
worker initial est tué, et les dépôts de source sont retirés. Deux
processus de relecture récupèrent des avis **différents**; l'appoint
déterministe M02 (pas d'appel au modèle) choisit de réconcilier la preuve
contradictoire ou de vérifier l'usage en pilote. Intervertir le compagnon
authentique et son sidecar dans les deux sens donne **COUNT_ONLY** avec
le reçu de chaque destinataire intact. Les autres cas couvrent un
checkpoint manquant, coupé, symlink ou trop ouvert, un token invalide,
STOP/révocation et un résolveur que l'on tente de réutiliser dans un
second fence.

[Preuve expurgée](evidence/authorized-advice-readback.synthetic.json).
Ce n'est pas une nouvelle conclusion Hermes, ni une activation de
service, ni une remise mobile réelle. Aucun corpus réel, Oracle ou
modèle n'est sollicité. Consommateurs attendus : garde locale M05 et
revue indépendante M06 sur les mêmes blobs.
