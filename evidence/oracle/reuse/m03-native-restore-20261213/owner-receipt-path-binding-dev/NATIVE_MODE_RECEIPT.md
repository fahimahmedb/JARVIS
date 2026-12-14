# M03 — frontière de lecture du reçu propriétaire sous mode natif 0600

## Question discriminante
Le nouveau callback M03 peut-il être consommé par un contrôleur sous UID distinct sans supposer de nouveaux droits ? Et un UID partagé peut-il tenir lieu d'autorité indépendante ?

## Source épinglée et portée
Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, persistence/sqlite/_holder.py blob 5ba985b0a26cdcf66e5ecca7aaac93e7cbe14770, lignes 156–202 et 546–565 : création du main en 0600, normalisation main/WAL/SHM en 0600 (exception explicitement prévue pour lien opérateur), writer avec WAL si disponible. Il s'agit du code amont exact, pas d'une observation d'Oracle. Ce test reproduit ces modes et un WAL actif avec SQLite réelle en bac à sable local, pas l'intégralité du StoreHolder ni le runtime Hermes. Le parent fixture 0755 isole la question de permission des trois fichiers. Identités synthétiques pour le reçu et callback birth double déclaré ; UID, absence de groupes supplémentaires et CapEff=0 des deux enfants vérifiés réellement.

## Exécution primaire
PID 678, Python 3.13.5 / SQLite 3.46.1, pipeline Python et tee exit 0 0.
- UID 65533 distinct PID 689 : main/WAL/SHM tous non lisibles, requête mode=ro OperationalError, callback exact False. Main et WAL intacts après ce refus.
- UID propriétaire 65534 PID 699 : trois fichiers lisibles, statut started, callback True ; ce même UID peut modifier puis restaurer le statut via une autre connexion réelle SQLite, sans changer l'inode. Callback False puis True. Cela démontre que mode=ro du lecteur et pin d'inode ne sont pas une autorité indépendante ni une protection contre un écrivain de même UID.
- Aucun élargissement de mode, deux enfants récoltés exit0, répertoires fixture supprimés. Les seules écritures visent cette base synthétique. Aucun accès hôte, PAT, réseau, M01/M04, R4, C2, B/E, ni changement de droit réel.

Test b1f153810101ea25181009a001640ab796116af9, journal 321fe8c55ae4ad64bcf25e378d256beeed753b92, helper et DDL contrôlés avant exécution. Le root du bac à sable sert à fabriquer les deux identités locales ; ce n'est pas une autorisation root/Oracle.

## Décision de raccord
BLOCK_LOCALIZED pour le raccord direct natif sous UID distinct si les fichiers sont effectivement 0600 sans mécanisme de lecture déjà autorisé ; aucun PASS de permission sur Oracle. Ne pas assouplir les protections, changer UID du service pour contourner, ouvrir SQLite en immutable ou réépingler une copie. Le prochain geste admissible, lors d'une admission explicite, est de vérifier l'autorité indépendante déjà prévue, ses droits effectifs sur la source exacte et la protection du writer/chemin/WAL, ou l'existence d'une interface de lecture authentifiée déjà autorisée. Sans cette preuve, conserver le refus fermé ; aucun nouveau développement de transport ou de registre. Les lots précédents restent utilisables au point de consommation réel, sans les rejouer.
