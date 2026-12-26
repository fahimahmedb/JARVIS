# JARVIS M06 — pilote d’archive chiffrée conservée (fixtures uniquement)

Ce pilote local crée une véritable archive GnuPG AES-256 de quatre fichiers fictifs, la conserve sur disque puis permet une restauration de contrôle dans une quarantaine temporaire, depuis un nouveau processus. Il ne sauvegarde ni vos projets ni vos fichiers personnels. La restauration de contrôle compare les octets et supprime sa propre quarantaine ; elle ne réactive aucun service. Le pilote initial non chiffré reste disponible séparément.

## Prérequis

Linux/POSIX, Python 3.11+ (3.13.5 effectivement testé), `/usr/bin/gpg` et `/usr/bin/gpgconf` (GnuPG 2.4.7 testé). Aucun réseau, installation, accès Oracle, sudo ou service permanent requis. Si GnuPG est absent, le pilote refuse de démarrer. Ne pas installer de dépendance uniquement pour cette démonstration sans décision explicite. Mac non qualifié pour ce pilote chiffré.

## 1. Créer une archive

Décompresser l’archive de distribution dans un dossier de confiance. Depuis ce dossier, créer un parent de stockage dédié, local et canonique, puis lancer :

```sh
mkdir -p "$HOME/jarvis-pilotes"
python3 -I -B m06_f24_retained_pilot.py create --output-parent "$HOME/jarvis-pilotes"
```

Saisir au terminal une phrase secrète aléatoire forte, 32 à 256 octets, conservée dans un emplacement distinct (p. ex. gestionnaire de mots de passe existant). La saisie n’est pas affichée. Ne jamais transmettre cette phrase au chat, dans Git, dans une commande, ni dans le dossier de l’archive. Ce pilote ne crée pas de clé durable pour vous. La création retourne `ARCHIVE_DIRECTORY`, `RECEIPT_SHA256` et `ARCHIVE_SHA256`. Le dossier `jarvis-f24-pilot-…` contient uniquement `backup.gpg` et `receipt.json`, mode 0600, dossier 0700. Conserver l’empreinte `RECEIPT_SHA256` indépendamment de l’archive. Ne pas recalculer une empreinte depuis un reçu suspect pour le faire accepter.

### Si la création est interrompue

La présence d'un dossier, même avec deux fichiers, ou d'une ligne `ARCHIVE_DIRECTORY` seule ne confirme pas la création. Exiger la sortie complète avec `PILOT_CREATED_SYNTHETIC_ONLY`, un code de sortie 0 et la conservation indépendante de `RECEIPT_SHA256` avant de considérer cette archive comme un nouveau point de récupération confirmé. En cas d'interruption ou de sortie incomplète, conserver le dernier point déjà confirmé ; ne pas écraser, supprimer automatiquement ni faire accepter le dossier non confirmé en recalculant l'empreinte depuis son propre reçu. Une nouvelle démonstration synthétique peut être lancée dans un dossier distinct si elle est utile. Ce comportement ne garantit pas la durabilité après une panne physique de l'hôte.

## 2. Vérifier la récupération ultérieure

Dans un nouveau terminal, remplacer les deux valeurs d’exemple par les valeurs de création :

```sh
python3 -I -B m06_f24_retained_pilot.py recover \
  --directory '/chemin/jarvis-f24-pilot-EXEMPLE' \
  --receipt-sha256 'EMPREINTE_SHA256_DU_RECU_CONSERVEE_SEPAREMENT'
```

Ressaisir la même phrase secrète. Verdict attendu : `PILOT_RECOVERY_VERIFIED_SYNTHETIC_ONLY` et exit 0. Un refus est exit 2, un blocage technique exit 1. Une archive, un reçu, une clé ou des permissions incorrects sont refusés ; la sauvegarde retenue n’est pas modifiée. Si la clé est perdue, ce pilote ne peut pas la récupérer.

L’empreinte indépendante atteste uniquement l’identité des octets du reçu attendu, pas l’autorité ou la date réelle d’un reçu. La protection de cette référence, la robustesse de la phrase secrète et la disponibilité d’un stockage indépendant restent sous responsabilité opérateur. Les tests ne prouvent pas la résistance à une panne physique de l’hôte, à un processus concurrent du même UID, ni la récupération des projets réels. Aucun STOP/reprise, runtime Hermes actif ou déploiement ne sont admis par ce pilote. Les extraits Hermes réutilisés sont épinglés au commit 750c82d8c6ea29fe0d431cd71d4baef86692eb64 et distribués sous MIT (m06_f24_pilot_assets/LICENSE.hermes).
