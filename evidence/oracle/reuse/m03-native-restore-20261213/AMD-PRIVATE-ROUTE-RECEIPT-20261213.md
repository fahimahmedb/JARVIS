# M03 — endpoints AMD, identité SSH et route privée — 2026-12-13

Reprise main 4a3694171ddac9fa774d0a42ab0c85470b1dad81, branche Architecte 55d35a96da4adf099798b592f81021979e121e7f ; reçu précédent DISTRIBUTED-DEV.md blob f3d4a8d5031771e1c21d0ac00f4726ceea51dd01. OWNER fournit les adresses depuis la console OCI et le chemin de son identité SSH existante sur Mac, clé publique .pub. Aucun octet de clé privée lu par le connecteur, copié, transféré ou publié ; SSH a utilisé l'identité existante localement sur Mac. Pas de nouvelle clé, route, règle, compte, permission, service ou dépense additionnelle engagée.

| Instance OCI (déclarée OWNER) | IPv4 privée observée | IPv4 publique utilisée pour SSH OWNER | Hostname OS observé | ED25519 SHA256 (trust préexistant Mac et présentation privée ARM identiques) |
|---|---|---|---|---|
| quant-worker-01 | 10.0.0.201 | 141.253.122.44 | quant-worker-01-vnic | u5+Lm9oOc5zqiZCnR8kpoOz4/l7g9UmqnPkrFxFm72M |
| quant-worker-02 | 10.0.0.11 | 158.178.204.183 | quant-worker-01-vnic-589811 | ZVQBurDmL5KwhXNIHVv0RNfq4scmW7jL3MzNuRoes0Y |

## Observations réelles
- ARM PID832818, UID1001 : ip route get des deux IP privées, dev enp0s6 src 10.0.0.233 ; aucune entrée known_hosts sous les deux IP privées dans le fichier testé ; aucun fichier public .ssh/*.pub trouvé par le contrôle borné. Aucun sudo.
- Mac PID26132 : fichier OWNER .pub existant, RSA2048 empreinte SHA256:0h7LYSESNdPmDnQ2fsGX+YB1gjVPl3TYQXSqdzgwHZM ; known_hosts contient déjà les deux IP publiques, dont empreintes ED25519 ci-dessus ; aucune entrée sous les IP privées. Pas de modification trust.
- Mac PID26161, deux SSH réels, chacun SSH_RC=0 : BatchMode, IdentitiesOnly, clé OWNER existante, StrictHostKeyChecking=yes, UpdateHostKeys=no, sans agent ni forwarding, commandes read-only hostname, id -u, ip -4 -o addr, getconf et MemTotal. UID1001 chacun ; IPv4 exactes ci-dessus, 974964 Kio MemTotal chacun, 2 CPU logiques chacun (ne pas assimiler aux OCPU OCI). Aucun calcul métier ni installation.
- ARM PID832905 : TCP22_REACHABLE 2/2 vers ces deux seuls endpoints privés ; collecte ciblée des clés publiques ED25519 via ssh-keyscan, comparaison avec les empreintes Mac préexistantes, PASS_MATCH_PREEXISTING_MAC_TRUST 2/2, PRIVATE_ROUTE_IDENTITY_ONLY PASS. Pas d'ajout à known_hosts, pas d'authentification ARM→AMD, pas de balayage réseau.

## Décision
PASS_SCOPE_M03_AMD_PRIVATE_ROUTE_AND_HOST_IDENTITY : partie adresse/route du BLOCK_M03_AMD_ROUTE levée, accès SSH OWNER Mac 2/2 prouvé. Le hostname OS du worker 02 diffère du nom OCI ; lier endpoint et empreinte, ne pas déduire une identité d'un hostname seul.
BLOCK_M03_AMD_JARVIS_AUTH : identité sortante dédiée non privilégiée ARM/JARVIS, autorisation correspondante côté AMD et confiance effectivement configurée pour cette identité non démontrées. Récupérer d'abord l'identité préexistante et la preuve d'admission M01/OWNER ; aucune copie de la clé OWNER ni création de droit implicite. Ne pas traiter accès ubuntu comme admission produit. Puis test synthétique léger ARM→AMD avec identité admise, comparaison de reçu, rupture/reprise/STOP selon DISTRIBUTED-DEV.md. Mac non requis dans la cible. Aucune charge modèle ou modification Quant ; état Quant non remesuré. M02 prioritaire, aucune qualification finale ou activation M03. Pas de modification ETAT ni du mandat ; reçu disponible aux autres jalons.
