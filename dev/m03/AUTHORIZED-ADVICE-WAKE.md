# M03 DEV : le wake natif constitue l’avis privé, sans destinataire présent

Mandat de référence : réalignement sur main, blob
`8892008c24d335f1de054f56235dbee350e92921`. Le nouveau maillon est le
**vrai wake du daemon** : le [raccord serveur #140](AUTHORIZED-ADVICE-READBACK.md)
relisait déjà un avis produit par un pilote. Ce lot ne refait ni cette
projection, ni le cadre M05, ni le transport OS M01 déjà couverts.
Il raccorde la production optionnelle de l’avis au travail réellement
pris et clôturé dans la file.

`AdviceWake.reader_factory` est fourni à l’`AuthorizedDocuments` existant ;
la configuration locale fournit le lecteur et le chargeur épinglés,
le plafond source et un répertoire privé **dans l’état de ce Store**.
La saisie de la demande, le modèle et une charge navigateur ne fournissent
jamais ces options. Le daemon réutilise `serve(..., step=...)` et appelle
`wake.cycle(Supervisor(store,...), controller)`. Pas de deuxième ordonnanceur,
de revendication ou de durée de bail supplémentaire.

- Sous le bail natif, le lecteur M04 vérifie les sept blobs et prépare
  le candidat sur cette même observation. Si une exigence structurée
  obligatoire manque après la vérification des octets, l'option DEV
  conserve **seulement** le comptage. Une erreur d’intégrité, de bail,
  de schéma, un STOP ou une lecture non admise ne deviennent pas un
  comptage par ce chemin. Aucun candidat n’est déduit du nombre.
- Après commit, le service recroise la ligne native, l’observation,
  le bail, le résultat, l’époque de STOP et l’approbation du propriétaire.
  Cela permet de constituer **uniquement la pièce privée** avec l'API
  M04 existante ; il n’utilise ni clé ni wire signé du destinataire.
  Deux fichiers privés prévus par le checkpoint sont créés au plus une
  fois, sans écrasement. Une coupure, collision ou erreur entre eux ne
  réinitialise pas le reçu, ne réacquiert pas de bail et ne reconstitue
  pas le candidat après coup. En cas de paire manquante ou incohérente,
  seule la lecture littérale vérifiée peut être retrouvée.
- La remise reste séparée : un autre processus vérifie la signature
  du destinataire et la même ligne SQLite avant de sélectionner l’avis
  et la citation. Le reçu documentaire n’a pas changé, l’avis n’y a pas
  été ajouté et aucun écho public n’est émis par le wake.

## Reproduire sur Linux, en DEV local

    python3 -B -m unittest -v tests.test_m03_authorized_advice_wake

Le nominal met un vrai wake de la file en sous-processus détaché, sans wire
destinataire, puis relit la pièce après sa sortie et le retrait des sources
fictives. Sept pièces, 19 recherches, 3 occurrences, un bail/tentative et
une vraie citation expurgée E04:1 TEST/FAIL au lecteur autorisé. Un second
wake n’effectue aucune nouvelle action. Les contre-tests couvrent STOP
avant départ, absence d’une preuve obligatoire et checkpoint préexistant
incomplet, sans réécriture ni nouveau reçu. Un STOP puis RESUME entre la
validation du reçu et le scellage bloque aussi l’ancien avis, en gardant
le comptage authentifié.

[Preuve expurgée de la recette](evidence/authorized-advice-wake.synthetic.json).
En attente de consommation par la fermeture d’image M01. Le test
ne déploie pas de service, ne lance pas Oracle, de corpus réel, de modèle
ou de transport privé, et ne constitue pas un essai iPhone.
