# L06A — réexécution M06 indépendante du journal de livraison

Le 17 décembre 2026 à 13 h 52 UTC, les **cinq tests ciblés** du lot 06A ont
été réexécutés en développement, sur deux versions distinctes du code.
Les deux lots se terminent avec le code **0**, bilan **5/5**. Les mêmes tests
ont été utilisés dans les deux lots ; ce ne sont pas dix cas différents.

| Entrée de reproduction | Résultat |
| --- | --- |
| [Code/test exact cités dans la livraison](https://github.com/fahimahmedb/JARVIS/tree/d214462eb4aaf16a23c935977d11682d07e9e4ff) | 5 OK, 0 échec ; 0,952 s |
| [Code et test au commit du dossier M04](https://github.com/fahimahmedb/JARVIS/tree/f4c015a33d55eaba33e0dae5d721d2738740f29a) | 5 OK, 0 échec ; 1,027 s |

Cas réussis dans les deux exécutions :
1. Manifestes et source à l’objet Git exact.
2. Schéma et permissions applicatives.
3. État de projet et vérification de tâche sans mutation du statut.
4. Syntaxe Python vérifiée sans exécuter le fichier source.
5. Refus d’une source hors manifeste ou d’un commit obsolète.

Environnement : deux répertoires isolés sur l'ordinateur cloud, dépôts Git
et bases SQLite synthétiques créés par les tests. Configuration Git globale
et système désactivée, protocoles Git non admis, aucun modèle lancé,
aucun accès Oracle ou iPhone. Les dix fichiers ci-dessous ont été vérifiés
avant exécution, par recalcul de chaque identifiant Git blob sur ses octets.

~~~sh
env -i PATH=/usr/bin:/bin LC_ALL=C.UTF-8 GIT_CONFIG_NOSYSTEM=1 \
  GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 GIT_ALLOW_PROTOCOL= \
  TMPDIR="$PWD" /usr/bin/python3 -B -S -m unittest discover \
  -s tests -p test_tools.py -v
~~~

| Fichier | Git blob du code cité | Git blob du dossier M04 |
| --- | --- | --- |
| `jarvis/__init__.py` | `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51` | `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51` |
| `jarvis/__main__.py` | `2e24af83ac209bdfbdd5d7f806b087bcc80f272b` | `2e24af83ac209bdfbdd5d7f806b087bcc80f272b` |
| `jarvis/core.py` | `480d30ac67f977a711deef82578776c0809b2371` | `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601` |
| `jarvis/daemon.py` | `b3d1bda80cd437dc6a066be8221790ab92c6a395` | `e96c5e6f9fbbaab1dc9305a830b77d3122fa0169` |
| `jarvis/memory.py` | `6c2328b5c22667545577d23dfa00878dd51961b4` | `74fe8113f3512d58450d3342d33ed8cdaebd8d56` |
| `jarvis/model.py` | `71287b14294f79ad41717548c161e94e1d8a5323` | `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4` |
| `jarvis/pilot.py` | `6d22e5c22bb94be262e495f7c18539800641900a` | `9f36c0d420620c9ff4ff3a883047d98063b44ff0` |
| `jarvis/supervisor.py` | `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea` | `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea` |
| `jarvis/tools.py` | `99ca8d04a6b01a396cf2a45fe462362451e4c60d` | `a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7` |
| `tests/test_tools.py` | `19917dd12a95fe97aa03826eef3004d979f0d784` | `19917dd12a95fe97aa03826eef3004d979f0d784` |

## Ce que ce résultat permet de dire

- La [SFD](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/lot-06/03_SFD.md#L2-L3)
  prescrit un périmètre applicatif de cinq outils locaux ; elle ne prouve
  ni OS sandbox ni identité d'exécution authentifiée.
- La [livraison](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/lot-06/DELIVERY.md#L2)
  et le [journal historique](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/lot-06/tests-focused.log#L1-L10)
  renvoient à une seule exécution ancienne. Le SHA-256 recalculé des 565 octets
  du journal correspond à celui cité : 4674261d35085fb174ebbece71c52e79fe02a8b2d7bd3a539d76a743153dcd6a.
  Les réexécutions M06 sont distinctes de ce journal, sans nouveau périmètre testé.
- **Aucune qualification L06B ni activation réelle n’est établie ici.** Aucun
  terminal général de JARVIS, navigateur, accès réel ou test Hermes–Qwen
  n'a été exécuté dans ces deux reproductions. Ne pas généraliser à la
  branche principale actuelle ni à la production.
