# M06 — retrait d'avis et rotation de l'autorisation au même bord

**PASS DEV de la frontière de remise locale.** Contre-épreuve propre basée sur le bord M03 [`1832d8b`](https://github.com/fahimahmedb/JARVIS/blob/1832d8bdacbf765ea3c4be04d331c569dbbba522/dev/m03/DOCUMENT-OBJECTIVE-WITHDRAWAL.md) et le [`NativeRelease` M05 exact `91151350`](https://github.com/fahimahmedb/JARVIS/blob/91151350b37b713eacd14fbbbcde68ae4c848123/dev/m05/lease-readback/native_release.py), 12 blobs de code vérifiés. Reprise des **deux mêmes demandes fictives** et du vrai reçu natif local; on n'ajoute pas de dossier ni de contenu. Les avis sont d'abord préparés sous la révision 1 de l'autorisation applicative, et le retrait T5 arrive sous vrai wire signé. Les deux contrôles ci-dessous ne diffèrent ensuite que par la révision de l'autorisation applicative vue par M05. Le droit d'accéder au reçu historique n'a pas changé.

| Remise après retrait | Sortie contrôlée |
| --- | --- |
| Préparation antérieure et autorisation applicative restée à révision 1 | Faits historiques seuls; ni conseil ni justification privée |
| Même préparation antérieure après rotation applicative de 1 à 2 | Vue **indisponible**, pas même les faits de l'ancienne préparation |
| Nouvelle préparation sous révision 2 et droit courant | Mêmes faits seuls, octet pour octet comme le premier contrôle |
| Préparation du nouveau sujet dans le même projet | Cadre de ce sujet inchangé |

Le cadre préparé pour une demande est refusé avant callback lorsqu'il est présenté à l'autre objet de remise, même avec le même destinataire. Ce refus ne consomme pas la demande correcte. Une vraie émission de la vue neutre consomme cependant sa préparation : la réessayer est refusé. Toutes les émissions de la recette portent `private, no-store, max-age=0`. Pas d'empreinte privée de reçu ni d'identifiant de tâche dans le cadre factuel. Deux baux et deux reçus, même résultat relu sous droit, aucun nouvel effet documentaire. [Terminal exact de la contre-épreuve](evidence/withdrawal-grant-rotation-independent.synthetic.json), exit 0.

**Ce que ça tranche.** La conservation du reçu ne suffit pas à conserver une préparation antérieure lorsqu'un droit applicatif tourne, et un retrait de l'avis n'efface pas un reçu encore lisible. Réfuté si une ancienne préparation émet des faits ou un avis après la rotation, ou si un nouvel appel valide ne peut plus obtenir ses seuls faits. Destinataires M03/M05 : ne confondre ni retrait et rotation, ni historique et droit de remise. La révision applicative est injectée par le banc DEV; ce n'est pas une rotation de clé privée réelle, un middleware d'appareil, une livraison navigateur, ni une traversée Oracle/Tailscale. Aucun socket, appareil, modèle, charge de production ou geste Owner.

```sh
python3 -IBS dev/m06/verify_m05_withdrawal_grant_rotation.py SOURCE_M03_1832D8B SOURCE_M04_07CA3E2 SOURCE_M05_91151350
```
