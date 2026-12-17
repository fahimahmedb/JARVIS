# M03 DEV : la vérification d’une signature ne prolonge plus le droit

**Mandat** : priorité M03 du commit `eec852a9579c343bd26b391ebfaa1d9864e9fd73`. Après avoir [refusé la prise d’un bail périmé](EXPIRED-APPROVAL-BEFORE-CLAIM.md), deux extrémités du même parcours restaient à fermer : l’admission et la remise.

Avant le correctif, la date n’était testée qu’avant le calcul de signature. Si l’autorisation expirait pendant ce calcul réussi, on pouvait encore enregistrer une admission ou obtenir le reçu natif. Désormais, le même contrôleur valide la date aussi à la fin de la vérification Ed25519. La vérification historique de l’ancien ordre lors d’une consultation par un destinataire encore autorisé conserve son rôle : elle ne renouvelle ni le droit d’exécuter ni le droit de consulter.

| Test sur signatures générées et horloge contrôlée | Résultat |
|---|---|
| Droit producteur devenu expiré pendant la première vérification | Zéro métadonnée, zéro admission, zéro bail |
| Droit producteur expiré pendant la dernière vérification sous verrou | Métadonnées déjà contrôlées, aucun enregistrement de demande, aucun bail |
| Droit destinataire expiré à la dernière vérification du reçu | Aucune remise à ce demandeur, SQLite inchangée; un nouveau droit valide peut relire l’exact même reçu |

68 tests de file, daemon, vérification, reprise et remise, 7 tests Ed25519, exit 0 au code `4fc85ec6bdaa56ccd9e6b9eabc1775c88bdc7090`. [Rapport](evidence/approval-deadline-after-signature.synthetic.json). [Vérification indépendante M06 du cas pré-bail détaché](https://github.com/fahimahmedb/JARVIS/blob/0e5e3de80f8d0a607bcc2258ecde39bcd39ac3e0/dev/m06/L06-ENTRY-AND-PLUGIN-CONSENT.md), sur le pin antérieur `e811fa9`, sans attribuer à M06 la preuve nouvelle. Prochain consommateur : M01 a reçu le pin exact pour rendre paresseuse l’ouverture du miroir dans le paquet lorsqu’une demande a déjà expiré. Aucun raccord opérationnel, effet partagé ou changement de délai ni de schéma.
