# M05 — native HTTPS cookie integration DEV (2026-12-13)

Reprise main c0531bebe7be0f7ee15bdc263f6bf1194a27c205 ; ETAT c44fb83256af269fec68b0b937678614b513e63e ; reçu précédent m05-community-20261213 cbf0f8b1ed2503f06083f56bcf03c273ce852940. Aucun rejeu des 14 tests auth/WS déjà réussis. M02 PID830408 en cours à la lecture, aucun nouveau processus Oracle sollicité. Clone public direct et raw du scratch impossibles (DNS) ; transfert des sources GitHub via Mac (transformation/transfert uniquement, PID25126), pas de runtime sur Mac. Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64.

## Identité native
Six fichiers upstream relus et SHA Git de chaque fichier entier contrôlé lors de la transformation. native.json : 16779 octets, SHA256 2fd74b622c00fa1e82826ee592253f1ee0ea00836c3c8b25b8da8cbd75e9884c. Pack compressé transféré, SHA256 vérifié dans scratch avant exécution. Le manifeste contient les noms sélectionnés et SHA256 de leur source. browser_credential.py entier exact ; autres extraits AST sélectionnés, docstrings/commentaires/format retirés, ast.unparse puis égalité AST structurelle contrôlée, pas des blobs entiers prétendus importés. License upstream MIT conservée. Sources :
- cookies.py 4e3bfee0f5e090f0f502ac2e079e9f633a1a6a5e ; webapp_sign_in.py 903e029f625e8b21d727a7b226fa4066090dc6b6 ;
- request_utils.py aa4085c9b64efb56fbdd04c62e28f38c44e7995c ; browser_credential.py c7580598b1ec49fc30ddb275d7307d40fcc3e178 ;
- web_server_boundary.py 4cd1aee5a80170aa921783e00edf5d9dff870bd4 ; middleware.py d3178caf4a6073211e63bbca012712f6702227f9.

## Exécution et correction
Scratch x86_64 local /tmp/m05-browser-dev, hors Oracle/Mac. Trois listeners FastAPI/Uvicorn 127.0.0.1 ports éphémères, TLS via certificat local jetable (SAN IP), route d'émission de jetons synthétiques, aucune vraie identité, aucun projet, aucun secret réel. Adaptateurs de test : état/prefixe/public_url, routes, comparaison des jetons fictifs, appel à _cookie_write_refusal. Ne pas utiliser ces serveurs de test comme application ni exposer leur route fixture-login.

RED : m05_browser_probe.py --pack native.json, Chromium/Playwright existants ; Page.goto https://127.0.0.1:43759/page => net::ERR_BLOCKED_BY_ADMINISTRATOR, avant navigation ; exit1, 0 contrôle navigateur terminé. Trois ports fermés 33917/44985/43759. BLOCK_M05_BROWSER_ADMIN_POLICY. Aucun contournement, aucun autre navigateur lancé. Ne pas relancer ce banc dans ce scratch tant que restriction inchangée.

Lot indépendant HTTPS, pas un contournement navigateur : m05_https_probe.py --pack native.json, env épuré, timeout30s, /opt/pyvenv/bin/python, httpx.Client trust_env=False et SSLContext CA=certificat jetable explicitement vérifié, aucune désactivation vérification TLS. Réelles requêtes réseau locales, en-têtes Origin/Sec-Fetch-Site synthétiques (pas générés par navigateur), cookie jar httpx réel ; les drapeaux déclarés vérifiés, pas enforcement par navigateur. 19/19 contrôles exit0 (https.log), trois ports fermés 45605/49635/52301. PASS_SCOPE_M05_NATIVE_COOKIE_HTTPS_FIXTURES. API 401 anonyme ; préfixes __Host- Secure/HttpOnly/SameSite=Lax/Path=/, __Secure- pour /hermes ; isolation par home entre deux gateways sur même hôte ; POST même origine accepté ; POST autre origine avec cookies refusé 403 et compteur inchangé, Origin absent/opaque/doublé/étranger refusé dans formes testées ; fallback origine HTTPS exacte accepté ; ancienne liaison refusée après rotation, login fixture neuf accepté ; renew après rotation n'émet pas de nouveau cookie de liaison ; clear retire AT/RT/provider du préfixe, cookie de liaison seul insuffisant ; Host étranger et cookie legacy nu refusés. Aucun vrai Basic provider/route password-login, middleware complet, reverse proxy, Webapp renderer, iOS, contrôle de terminal ni production dans ce lot. Les tests précédents du fournisseur et des WebSockets restent distincts. Limite : requêtes directes avec métadonnées fabriquées par le test, pas preuve de la génération correcte de ces en-têtes par Safari ; ne pas prétendre qu'un en-tête client non navigateur prouve son identité. Le challenge de même site est une simulation réseau réelle, pas attaque d'un site réel.

## Suite
Raccordement restauration M06 à l'invalidation de la génération et des clés ; chemin natif de sign-out à préserver. Stock renderer et transport privé Oracle restent bloqués par permissions/absence dans chemins testés et admission ; ne pas rejouer le refus EACCES. Le navigateur devra être éprouvé dans une enveloppe autorisée distincte, puis iPhone. Pas de nouvelle couche auth, de serveur produit, d'achat ou de service persistant. Quant non consulté/modifié ; état Quant et facture globale UNKNOWN. Pilote L09A hors ligne toujours disponible.

## Identités exactes
- native.json: 6f9cdeb8fc88b15e9408a81ec6ce585e68ccf4d2
- m05_browser_probe.py: 30d5777c09d8500d4737946c5910ac9639aea48d
- m05_https_probe.py: 2cf2f249ef8c89844adb397a2c53e4f978da2b15
- browser-first.log: 0b0311c02469d34326ccf33c00db23e6d93bc348
- https.log: dd88509882c4c5a53712c631cae03914cbd2b358
- LICENSE.hermes: 6dd14de3f2831fa3022aaa0ac8012d103cf18fd4
