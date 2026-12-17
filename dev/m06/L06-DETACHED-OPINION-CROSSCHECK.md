# M06 — Vérification indépendante de l’avis documentaire après séparation des processus

Consigne relue : [mandat de reprise M06](https://github.com/fahimahmedb/JARVIS/blob/eec852a9579c343bd26b391ebfaa1d9864e9fd73/docs/JARVIS-Realignement-Agents-2026-12-17.md#M06), blob `8892008c24d335f1de054f56235dbee350e92921`. Risque de livraison : un avis authentique mais d’une autre demande pourrait rendre une recommandation erronée alors que les compteurs sont tous exacts.

## Décision de remise par capacité

| Capacité | Verdict indépendant | Limite et destinataire |
|---|---|---|
| Le même avis privé reste lié à son exécution après arrêt du worker | **PASS DEV** pour la récupération `886f1761b66a7935e1abb657dd1a515cfa4f47bf` au-dessus du vrai Store `f05650fceb5bf92142e70a553216ba315360894a`. Les deux producteurs s’arrêtent par SIGKILL dans leurs propres fixtures après le checkpoint. Le lecteur repart dans un autre processus et ne peut plus accéder aux Git synthétiques, qui ont été retirés. | Ce test ne rend pas le checkpoint durable contre perte disque ou rollback ni un reçu d’exécution exportable et signé. L’autorité d’admission et la lecture résultat sont signées ; le terminal publié n’est pas une autorité. |
| Un autre avis valide et ses propres pins ne remplacent pas le résultat exact | **PASS DEV 4/4 refus**, deux vrais sujets et deux stores. Les avis sont contraires, les cinq compteurs strictement identiques (7 pièces, 19 recherches, 3 termes, 3 lignes, 3 occurrences). On garde le readback authentifié de la cible. Octets seuls et octets accompagnés des pins de l’autre donnent zéro avis dans les deux sens. Les deux bons avis repassent ensuite ; chacun reste à un seul bail et reçu, état et reçu inchangés. | Un seul avis échangé mais visible, ou un deuxième bail/reçu, réfuterait ce verdict. Le composant de reprise impose ces refus au readback ; M03 et M05 doivent garder le même sujet et la même autorité au point de rendu. |
| De la décision récupérée à la remise privée | **UNKNOWN in vivo.** Ce témoin s’arrête au retour d’un avis dans un processus DEV. [M02](https://github.com/fahimahmedb/JARVIS/blob/5114d18b001045bcbd17c2a1f5afc7cb1341aa66/evidence/dot/m02-l06-native-20261217/recovered-direct.json) ajoute une règle déterministe qui sait consommer le résultat de reprise sans modèle (résultat producteur non réexécuté ici). | Le dépôt reste sur une branche : aucun service, route privée, livraison M05, iPhone ou hôte Oracle atteint par ce témoin. Revue indépendante suivante à faire sur le pin consommateur M03/M05, même contexte de destinataire et refus après retrait. |
| Apprentissage / performance | **Aucun gain attribuable à Astra ou au modèle** par ce raccord. Le contrôle causal d’identité ne dépend ni d’Astra ni du modèle. TERNE reste une régression ; R09 reste PARK. | Une comparaison à protections et budget égaux sur un cas inédit est nécessaire pour un gain nouveau ; aucun lot F29, R8, N4/N5, ni restauration réelle ne découle de cet exercice. |

## Reproduire le nouveau delta seulement

Reconstituer la fermeture des **28 blobs** de [recovered-direct-pins.json](https://github.com/fahimahmedb/JARVIS/blob/5114d18b001045bcbd17c2a1f5afc7cb1341aa66/evidence/dot/m02-l06-native-20261217/recovered-direct-pins.json) dans l’arborescence d’un scratch privé, puis copier `dev/m06/m06_cross_opinion.py` à sa racine. Exécuter depuis cette racine :

```sh
GIT_CONFIG_GLOBAL=/dev/null PYTHONDONTWRITEBYTECODE=1 python3 -BS m06_cross_opinion.py
```

CPython 3.12.16, Linux, exit 0. [Terminal expurgé](./detached-opinion-crosscheck.synthetic.json). Aucun dossier réel, secret, accès réseau, installation, modification de droits, changement de seuil, fusion, restauration ou service. Chaque variante construit sa propre clé fictive et sa propre base, sans émettre de demande en dehors du banc.
