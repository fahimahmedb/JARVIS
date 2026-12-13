# COORDINATEUR — M02, acquisition bornée des quatre wheels PM — 2026-12-13

Base main 84634ecb5dc4117c7775a12f3fba753f4c675d0a, ETAT blob 9e71a7e921eb4a6d85a0391d88308b0ce1cc0561, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df, AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce, ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682, rôle 977a967820a1a934edeb212453a0373a813e32fa. Reprise exclusive du chat M02, ordre de continuation explicite. Autorisation OWNER 01h28 Paris, Sentinel_a024f2874a888191bb061f2d88fe7789, transmise par OWNER dans le relais : quatre fichiers exacts seuls, 275506 octets, coût supplémentaire nul, volume existant, dossier privé dédié, tailles/SHA256 ; aucun autre fichier, installation, exécution de fichiers téléchargés, publication PM, modification de permissions existantes, accès Quant ou clic personnel. Identifiant Sentinel rapporté par OWNER, non introspecté. Inventaire précédent 889deb0fa7ed31b676cff615cde33fdc790ab8ec, blob 24630998716f70a6156995cb4191d5e23c20ac57 ; 0/4 dans le périmètre, pas de rejeu. Canari da1ae831ceb111654f58dd58ea906f6852042b32 non rejoué.

## Admission financière bornée

Attestation OWNER du forfait actif Always Free, déjà reçue cf80ec408a011d402538004f2785b7b15513883d, blob bbe55871c4b0a1b6917f22b2363819c4c45a7ba5, réaffirmée dans le relais. Tarif officiel relu https://www.oracle.com/cloud/price-list/ section Networking : Inbound Data Transfer = Free ; premiers 10 TB/mois sortants gratuits. FAQ https://www.oracle.com/cloud/free/faq/ : distinguer compte Free Tier et compte payant avec ressources Always Free. Décision d'admission pour cette acquisition seule : attestation OWNER + tarif officiel + réemploi volume déjà provisionné, pas d'upgrade, ressource nouvelle ou fallback. Facture, quota global et statut authentifié indépendant UNKNOWN ; aucun accès console. Ne pas étendre cette décision au reste du manifeste.

## Exécution et challenge

Appareil Oracle 8ceea4d9-4c05-4e47-8030-07f293642676 (quant-p0-targer), start_process PID 810246, sous sudo -n -u jarvis-qual, env -i, Python système -I -B et timeout 120. Garde hostname/ARM64 et UID/GID/groupes 994/987/[987], HOME réel 0700, répertoire toolchain-pins-20261212 de même filesystem et privé, réserve 18000000 Kio + 275506 octets. Choix coordinateur : nouveau dossier dédié wheelhouse-pm-20261213 sous HOME, créé 0700 si absent, aucun chmod/chown ; si existant, refus contenu inattendu et contrôle de tous les pins présents avant réseau, NO_CHANGE_REQUIRED pour fichier conforme. Refus symlink, hardlink, propriétaire/mode/taille/hash non conformes, changement d'identité pendant lecture, écrasement interdit (O_EXCL), pas de retry/fallback. Quatre URLs HTTPS exactes du reçu inventaire, proxy désactivé, TLS vérifié, aucune redirection, HTTP 200, encoding identity, taille bornée à pin + 1 octet, SHA256 avant écriture puis lecture de vérification, fsync, contenu final exact. Aucun code wheel importé ni exécuté, aucun autre téléchargement intentionnel, aucune installation, aucun accès direct Quant. 275506 octets payload, pas mesure du trafic total. Contre-exemple traité : un fichier existant incorrect ou un dossier non privé arrête avant tout téléchargement ; des métadonnées publiées ne remplacent pas le rehash local. Pas de test négatif injecté sur Oracle.

Sortie directe, confirmée par read_process_output offset 0 :

```text
PASS_PM_WHEEL_DEST_GUARDS /var/lib/jarvis-qual/wheelhouse-pm-20261213 uid 994 gid 987 mode 0o700 device 2049 free_bytes 24148418560
ACQUIRED packaging-26.3-py3-none-any.whl 129956 d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c
ACQUIRED ruamel.yaml-0.18.16-py3-none-any.whl 119858 048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba
ACQUIRED tomli_w-1.2.0-py3-none-any.whl 6675 188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90
ACQUIRED truststore-0.10.5-py3-none-any.whl 19017 9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c
PASS_PM_WHEEL packaging-26.3-py3-none-any.whl 129956 d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c
PASS_PM_WHEEL ruamel.yaml-0.18.16-py3-none-any.whl 119858 048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba
PASS_PM_WHEEL tomli_w-1.2.0-py3-none-any.whl 6675 188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90
PASS_PM_WHEEL truststore-0.10.5-py3-none-any.whl 19017 9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c
PASS_SCOPE_M02_PM_WHEELS_STAGED_NO_INSTALL 4/4 verified_bytes 275506 new_payload_bytes 275506
Process completed with exit code 0 (runtime: 0.16s)
```

## Décision

PASS_SCOPE_M02_PM_WHEELS_STAGED_NO_INSTALL ; BLOCK_PM_LOCAL_WHEELS_NOT_FOUND_IN_SCOPE levé pour les quatre pins PM uniquement. 4/4 présents et vérifiés au moment de ce lot ; aucun doublon dans la destination, stock global hors inventaire UNKNOWN. Aucun changement de permission existante, aucun nouveau service/activation, aucun test du runtime PM. Pas de contrôle Quant exécuté dans ce lot ; continuité Quant non démontrée par lui. Historique d'appels consulté pour éviter un doublon, sans relancer les observations historiques. Les deux archives Python/uv et leur extraction/témoins restent acquis. BLOCK_PM_STORE_INTEGRATION_NOT_DEMONSTRATED et BLOCK_REAL_M02 maintenus ; 72 autres base et build hors admission, disponibilité globale UNKNOWN.

Prochaine action : admission OWNER distincte pour publication amont native des deux outils locaux dans store privé et préparation runtime PM indépendant avec exactement ces quatre wheels, hors réseau dans enveloppe dédiée qualifiée, sans fake facts/stamp ni install implicite ; rehash au point d'usage, vérifier le runtime, aucune autre dépendance ni modèle/projet réel. Ordre statique : reçu 338b8fb9c6df92cd7a1febbbe2566fe276b0501c blob 46c4075b8197bea87fa6e048841222b3e9423a86. STOP sur frontière explicite actuelle (publication PM et installation interdites) ; pas d'extension de la consigne générique de continuation à cette frontière. Aucun travail d'arrière-plan, aucun autre jalon repris.
