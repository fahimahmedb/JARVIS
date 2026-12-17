# M06 — recompter les deux résultats de la copie sans service

Une vérification indépendante des valeurs affichées en DEV par M05.
Le [reçu M01 épinglé](https://github.com/fahimahmedb/JARVIS/blob/c12b7916388efb321e94cb175fbe37fb1345a5ef/evidence/dot/m01-ordinary-service-20261217/real-document-results.json)
concerne deux pièces du même [commit réel](https://github.com/fahimahmedb/JARVIS/tree/f4c015a33d55eaba33e0dae5d721d2738740f29a),
sur une copie fermée du dépôt. Le vérificateur consomme trois fichiers
**déjà autorisés et fournis explicitement** par l’opérateur. Il n’ouvre
aucun chemin issu du reçu, ne lance pas un worker, n’accède pas à Oracle
et ne réaffiche aucun extrait.

~~~sh
python3 -B -S -m dev.m06.recheck_copy_counts \
  --receipt resultats-copie.json \
  --expected-receipt-sha256 e9dafea9d8e1715a98a308988e8a6809bccf50408a447859c7a390d82727f369 \
  --roadmap copie-roadmap.md --mandat copie-mandat.md
~~~

[Vérification de la vue M05](https://github.com/fahimahmedb/JARVIS/blob/ad8707abafd15ef49b7805eb4173043aee82b093/dev/m05/m01-copy-results-preview.html) :
empreintes Git, SHA-256 et tailles recalculés séparément sur les deux pièces,
puis recomptage des lignes LF qui contiennent le terme, sensible à la casse.
Résultat exact observé par M06 sur les octets Git épinglés :

| Pièce | M03 | INT01 |
| --- | ---: | ---: |
| ROADMAP | 4 | 3 |
| MANDAT | 0 | 2 |

**0 = recherche effectuée, sans correspondance littérale** ; ce n’est
pas un état manquant ou une panne. Une mauvaise empreinte du reçu, des octets
différents ou la seconde pièce passée à la place de la première sont refusés.
Ces quatre chiffres valident des occurrences dans cette copie, pas une
conclusion sur le contenu, le runtime, un accès natif, la fraîcheur de la
branche au-delà du commit ou une livraison en production.
