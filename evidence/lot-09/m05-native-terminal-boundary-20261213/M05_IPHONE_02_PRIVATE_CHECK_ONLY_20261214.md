# M05 — essai 02 : préparation privée native, accès fermé

## Reprise et autorité
OWNER #7697051722, admission unique 14/12 12:20 CET. Reçu précédent #7686264556 / ef2df636d7f26911b88533a9ae305383d7051aeb (blob 25bf56b6636a4b8ac208ab0d028298b82e4cdb39). Main 6f4b1dcf6771ef2d25f8ce6770f72422a330ef71, AGENTS 3a7a61ce0b221d60ae0cca7a4252169a918a1304 ; PR27 8c308fb9a99702019d884c518232641af0e45fe1 ouverte, non fusionnée. Branche de preuve distincte. Aucune activité M05 nouvelle publiée après admission au relevé initial ; absence de publication ≠ preuve de quiescence. Préflight hôte et création exclusive de la seule identité 02, sans réinitialisation.

## Résultat
PASS_SCOPE_M05_02_PRIVATE_INSTALL_AND_REAL_CLOSED_CHECK_ONLY. Candidat exact d753f9ee2dc61e26bb66ffa2251eb6508a4980f5 blob 8e540054694828011fcd465528c609f49d30cb72, SHA256 9b3bc2d2c6a3828aca4c8d54fc90cac3b07e11f38225d0e4092b3b29af6c4a8a, 79375 octets. PID856568 relevé UID1001 : disque libre24297046016 B, /run libre1247305728 B, shm utilisé57085952 B, MemAvailable11269884 KiB, swap0, aucun UID994 ni service JARVIS/Quant actif dans les filtres observés, identité 02 absente ; politique sudo existante. PID856591 : permissions exactes avec -I -B vérifiées avant écriture ; source Git blob et SHA256 rehashés, garde historique exacte et préfixe de main avant allocation exécutés, stock/renderer/DOM reçus réconciliés, garde NET_CODE exacte en lecture seule sur transport fermé PASS. Création exclusive root0700 et deux fichiers root0400 O_EXCL/O_NOFOLLOW, contenu relu ; aucune mutation historique. PID856642 : exécution réelle sudo -n /usr/bin/python3 -I -B /run/jarvis-m05-iphone-once-02/launcher.py --check-only, exit0 ; pins et exactement deux fichiers, ni CONSUMED ni terminal.json, aucune unité JARVIS active. Les trois terminaux sont relus ci-dessous.

## Prochain geste et limites
BLOCK_OWNER_SYNCHRONIZATION : uniquement lorsque OWNER dispose simultanément du Terminal SSH Mac habituel et de Safari iPhone avec Tailscale connecté, lancer une seule fois depuis son terminal :
```sh
sudo -n /usr/bin/python3 -I -B /run/jarvis-m05-iphone-once-02/launcher.py --owner-run
```
Entrée uniquement au prompt de synchronisation des contrôles fermés (15s) ; Safari uniquement au signal OUVERT, secret éphémère affiché localement, jamais transmis au chat/GitHub. Consulter, se déconnecter, Entrée dans Terminal pour fermeture anticipée ou TTL 60s. Aucun rejeu sur refus, aucun reset. Relire terminal.json et fermeture réelle après geste ; observation OWNER du rendu et refus distincte des événements auth serveur. Ne pas présumer appareils prêts à partir de leur statut online. OWNER peut demander assistance d'affichage du terminal sans lecture du secret, aucune mise en route par le titulaire à cette étape.

Essai 01 CONSUMED préservé, essai 02 non consommé au dernier relevé, owner-run NON_EXECUTED, pas d'ouverture effective ni Safari, aucune nouvelle permission, Funnel/public, coût additionnel engagé, accès projet réel, modification Quant ou activation permanente. Relevés ponctuels, pas verrou global ni garantie future ; /run éphémère. INT01–07 préservés, aucune qualification C01/C10/N4/N5 nouvelle, F21/F22 PARK. Aucun autre lot indépendant discriminant identifié avant synchro. Aucun main/ETAT, Work/Codex/automation.

## Terminaux primaires
### PID 856568

```
[Reading last 9 lines (total: 9 lines)]

UTC 2026-12-14T11:33:29.120275+00:00 UID 1001
IDENTITY02_EXISTS False
ROOT_FREE_BYTES 24297046016 RUN_FREE_BYTES 1247305728 SHM_USED_BYTES 57085952
MEM MemAvailable:   11269884 kB SwapTotal:             0 kB
UID994 rc 1 count 0 stderr_present False
ACTIVE_JARVIS rc 0 count 0 stderr_present False
ACTIVE_QUANT rc 0 count 0 stderr_present False
POLICY --check-only rc 0
POLICY --owner-run rc 0
✅ Process completed with exit code 0 (runtime: 0.08s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```

### PID 856591

```
[Reading last 5 lines (total: 5 lines)]

PASS_CONSUMED_PREDECESSOR_EXACT_READ_ONLY
PASS_NEW_BUNDLE_AND_DOM_RECEIPTS_RECONCILED
PASS_FRESH_MAIN_PREFLIGHT_PREFIX
PASS_FRESH_CLOSED_TRANSPORT_BEFORE_INSTALL
PASS_STAGED_PRIVATE_02_EXACT 9b3bc2d2c6a3828aca4c8d54fc90cac3b07e11f38225d0e4092b3b29af6c4a8a 79375
✅ Process completed with exit code 0 (runtime: 0.25s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```

### PID 856642

```
[Reading last 3 lines (total: 3 lines)]

PASS_CONSUMED_PREDECESSOR_EXACT_READ_ONLY
PASS_OWNER_LAUNCHER_EXACT_COMPILE_AND_CLOSED_TRANSPORT_PREFLIGHT
PASS_02_PRIVATE_PINS_AND_NO_CONSUMPTION_NO_ACTIVE_JARVIS
✅ Process completed with exit code 0 (runtime: 0.20s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```
