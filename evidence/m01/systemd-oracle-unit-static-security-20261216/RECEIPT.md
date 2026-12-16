# M01 — revue statique de sécurité de l'unité Oracle

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M01_SYSTEMD_UNIT_STATIC_SECURITY_PROFILE` / `PARK_EFFECTIVE_HOST_POLICY_AND_COMPATIBILITY` / `UNKNOWN_ORACLE_RUNTIME_CONFIGURATION`.

## Sujet exact et provenance

- Snapshot de base : `main` @ `a3fa4dc756695652ee994d4f04acfcd550f8cde6`.
- `deploy/systemd/jarvis-oracle.service` : blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`.
- `deploy/systemd/jarvis-oracle.timer` : blob `0e25a087894f8f706ddac059f0e830633ba0b5ed`.
- Les deux blobs ont été relus à ce snapshot exact et correspondent aux octets testés.

## Vérifications réellement exécutées

Environnement scratch local : systemd `257 (257.9-1~deb13u1)`.

- Les deux unités exactes ont été copiées dans une racine temporaire.
- La dépendance `quant-local-model.service`, le fichier d'environnement et les exécutables ont été remplacés par des fixtures synthétiques inertes ; aucun programme JARVIS ou modèle n'a été exécuté.
- `systemd-analyze --root=<scratch> --recursive-errors=no verify jarvis-oracle.service jarvis-oracle.timer quant-local-model.service` : exit 0.
- `systemd-analyze --offline=yes --root=<scratch> --no-pager security jarvis-oracle.service` : exit 0 ; niveau d'exposition annoncé `4.2 OK`.
- `git hash-object` des deux fichiers copiés : égal aux blobs Git épinglés ci-dessus.

Une première construction du scratch avec des symlinks absolus vers les exécutables hôtes a échoué par boucle de symlink, car les chemins absolus étaient résolus dans la racine alternative. Le test a été corrigé avec des exécutables fixtures simples ; le résultat PASS ci-dessus concerne cette exécution corrigée.

## Observations statiques

Protections déjà présentes : utilisateur/groupe non-root dédiés ; `UMask=0077` ; `StateDirectoryMode=0700` ; `NoNewPrivileges=yes` ; `ProtectSystem=strict` ; `ProtectHome=yes` ; `PrivateTmp=yes` ; `PrivateDevices=yes` ; protections kernel/cgroups ; `RestrictSUIDSGID=yes` ; liste de capabilities vide ; `IPAddressDeny=any` avec exception `localhost` ; limites CPU, mémoire, tâches et durée.

Le profil générique signale notamment l'absence de `ProtectProc`, `ProcSubset`, `ProtectClock`, `ProtectKernelLogs`, `ProtectHostname`, `LockPersonality`, `RestrictRealtime`, `RestrictNamespaces`, `SystemCallArchitectures`, `SystemCallFilter`, `MemoryDenyWriteExecute`, `PrivateUsers`, `PrivateNetwork`, `RemoveIPC` et `RootDirectory/RootImage`.

Ces éléments sont des recommandations heuristiques de `systemd-analyze security`, pas des vulnérabilités démontrées. Aucun de ces réglages n'a été ajouté. En particulier, `PrivateNetwork=yes` changerait l'espace réseau et pourrait couper un accès loopback attendu ; réduire `RestrictAddressFamilies` ou ajouter un `SystemCallFilter` sans connaître les dépendances exactes pourrait casser le service. Compatibilité applicative et comportement effectif restent à qualifier.

## Limites et non-effets

- Contrôle statique et scratch uniquement : aucun gestionnaire systemd réel, `systemctl`, service, timer, processus, hôte, cgroup, BPF réseau, drop-in installé ou fichier `/etc/jarvis/oracle.env` réel inspecté.
- Oracle `quant-p0-targer` annoncé OFFLINE au relevé de reprise ; aucun accès distant tenté.
- L'unité `main` conserve `Requires=quant-local-model.service`. Ce comportement de pull-in reste le sujet distinct des PR #101 et #115 ; ce reçu ne le modifie ni ne l'autorise. Ne pas activer le timer, démarrer l'unité, fusionner ou promouvoir les candidats.
- Aucun droit, jeton, secret, configuration, quota, coût, STOP, service Quant, donnée ou projet réel modifié.

## Prochaine action

Lorsque Oracle sera réellement disponible et que le contrôle read-only sera admis : relever l'unité chargée, les drop-ins, les propriétés effectives et le support effectif du filtrage réseau, sans démarrage ni activation. Toute modification de hardening attend une vérification des dépendances applicatives et une admission distincte.
