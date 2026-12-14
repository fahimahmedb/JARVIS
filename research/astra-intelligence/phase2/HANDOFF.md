# Astra II · Point de reprise du 14 décembre 2026 à 01 h 35 UTC

**Mission interrompue à la demande de l’OWNER. Développement suspendu.** La branche de sauvegarde est `research/astra-intelligence-phase2`. Le dernier code est au commit [6b9846978fe015e2ae91a37404531242d0b865bd](https://github.com/fahimahmedb/JARVIS/commit/6b9846978fe015e2ae91a37404531242d0b865bd). Les journaux supplémentaires ont été publiés au commit [452d8d7efb1f3414975653cd9f492edb006914fb](https://github.com/fahimahmedb/JARVIS/commit/452d8d7efb1f3414975653cd9f492edb006914fb). Les commits suivants de sauvegarde ne changent aucun code. Retrouver la révision de ce document avec `git log -1 --format=%H -- HANDOFF.md` depuis ce répertoire. Aucune expérimentation nouvelle après l’ordre d’arrêt.

**Premier geste à la reprise autorisée** — comparer les changements GitHub depuis [la dernière lecture](evidence/cutoff.json) et reprendre au §1. Si aucun changement de fond ne modifie le raccord, vérifier seulement les diffs touchés par le dernier ajout de `skill_preamble`. La principale dette scientifique est ensuite le raccord du jugement stratégique aux entrées effectivement disponibles de M03. Aucune attente d’Oracle ne bloque ces travaux indépendants. Aucun ordre de mise en service.

## 1. Reprise sans reconstruction

1. Repartir du dépôt privé `fahimahmedb/JARVIS`, copie locale de travail `/workspace/astra` si toujours disponible. Confirmer l’identité du dépôt et l’état local. Préserver toute modification concurrente. Utiliser un clone Git complet avec les objets des autres branches pour les essais de raccord. Se placer sur la branche Astra II, jamais sur celles des titulaires. Ne pas fusionner main dans la livraison historique. L’ancêtre [b29742e7f235d93474345e0c4c046704470565e0](https://github.com/fahimahmedb/JARVIS/tree/b29742e7f235d93474345e0c4c046704470565e0/research/astra-intelligence) et ses huit documents, tests, fixtures, diffs et résultats sont intacts. Tous les ajouts sont dans `research/astra-intelligence/phase2/`.
2. Consulter le dernier `AGENTS.md` de main, le delta de `MANDAT.md`, `ROADMAP.md`, `ETAT.md`, `roles/README.md`, les six contrats ci-dessous, les PR concernées et la suite de [#21 après le commentaire 7684649444](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7684649444). Identifier tout terminal devenu réutilisable. Lire les consignes OWNER [7683974687](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7683974687) et [7684363080](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7684363080) avec leurs éventuels remplacements. Un rapport tiers n’est pas un terminal observé par Astra.
3. Lire [INVENTAIRE](INVENTAIRE.md) pour chaque identifiant, sa référence S, sa mesure, son contre-exemple et sa suite. Les codes S de la bibliographie se distinguent des règles S01–S10 de M03. Consulter [S01–S27](../SOURCES.md), [S28–S40](SOURCES.md), les [protocoles hérités](../EXPERIMENTS.md) et [l’historique des commits de code](evidence/code-history.txt). Ne pas réécrire les prototypes historiques. Le SHA-256 de chaque fichier de ce lot, hors manifeste lui-même, est dans [SHA256SUMS](SHA256SUMS). Les objets Git s’obtiennent par `git ls-tree -r HEAD -- .`.
4. Le point d’arrêt laisse une dette précise. [patches.log](evidence/patches.log) porte sur `1ba6b52`. La dépendance `protocol → evidence` et le contenu du module ont changé à `6b98469`. Les variantes M02, M06 et all doivent être régénérées et vérifiées. Ne pas relivrer leurs anciennes empreintes comme actuelles. La première commande DEV proposée lors d’une reprise explicite est `python3 -I -B bundle.py test` dans ce dossier. Le mode existant vérifie les six sorties ensemble dans des copies jetables. Archiver la sortie sous un nouveau nom, comparer aux empreintes antérieures et conserver toute erreur avant correction. Ne lancer aucun autre lot historique par réflexe.
5. Les caches `/workspace/scratch/hermes`, `/workspace/scratch/yaml`, `/workspace/scratch/dom` et `/workspace/scratch/style` ne sont pas requis pour lire la branche. Ils peuvent disparaître. Les dépendances exactes et les moyens de les retrouver figurent au §6. Ne pas prendre `/workspace/canon`, copie de la première main, pour le dernier état GitHub.

Contrôles de sauvegarde depuis la racine d’une copie propre, sans modèle ni service.

```sh
git status --short --branch
git ls-remote origin refs/heads/research/astra-intelligence-phase2
git merge-base --is-ancestor b29742e7f235d93474345e0c4c046704470565e0 HEAD
git diff --name-status b29742e7f235d93474345e0c4c046704470565e0 HEAD
cd research/astra-intelligence/phase2
sha256sum -c SHA256SUMS
```

## 2. Avancement estimé

**Environ 65 % du mandat de recherche et de préconstruction**, avec une incertitude d’au moins dix points. Estimation de travail à la coupure, sans mesure du temps restant. Pondération d’Astra, sans changement du référentiel INT.

| Poste du mandat | Crédit provisoire | Justification |
|---|---:|---|
| Réconciliation et décisions | 13/15 | A–I couverts, références et contre-exemples reliés. Rapprochement des dernières communications à maintenir et revue d’exhaustivité à terminer. |
| Composants et raccords | 27/40 | Huit modules Python, raccords sur plusieurs modules réels, banc DOM, diffs amovibles. Plusieurs fonctions dépendent encore de faits et décisions fournis à la main. |
| Préqualification et économie | 13/25 | Oracles, essais contradictoires, coûts locaux et mesures d’échecs disponibles. Interactions observées en situation, contrôles à budget égal et gain de transfert demeurent insuffisants. |
| Transmission, préparation native et reproductibilité | 12/20 | Plans TI et retours arrière prêts en partie. Derniers diffs à contrôler, vérification consolidée et raccord aux contrats réels à finir. |

[Inventaire](INVENTAIRE.md) à la coupure, **62 décisions** dont 38 VALIDATED_DEV, 3 READY_FOR_INTEGRATION au sens DEV, 3 NEEDS_NATIVE_QUALIFICATION explicites, 12 PARK, 3 REJECTED, 2 BLOCK et 1 UNKNOWN. Ces états concernent des propriétés de tailles différentes. Les 41 lignes testées ou prêtes côté DEV ne constituent pas 41 capacités opérationnelles. Les nouveaux contrôles `first_body` et `skill_preamble` prolongent I01 et E02. **Aucune campagne avec le modèle réel lancée par Astra II, aucune activation et aucun niveau N4/N5 attribué.** Aucun pourcentage d’intelligence acquise ne peut être tiré de ces chiffres.

## 3. État canonique connu et réemploi

[Ouverture](evidence/github.json) avec 25 PR recensées et [45 branches](evidence/branches.txt). La main est passée de `2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab` à `81b8694ab33b12c9670fdd8053eff1047178bdfc`, avec le seul changement de `AGENTS.md`, blob `249e6b3433728474cd5f68ff8f4e6aa2bc1ec2e0`. La [dernière vue connue](evidence/cutoff.json) conserve les quatre changements de têtes hors Astra, le passage de 278 à 303 commentaires et les liens des 25 ajouts. La dernière lecture de #21 est antérieure à l’ordre d’arrêt. Les PR sont des repères datés, leur statut courant devra être relu.

| Titulaire | Tête ou PR de référence et surface canonique | Acquis des titulaires à conserver |
|---|---|---|
| M01 | PR #25 fusionnée, tête `9e8d1f8709046266bf9bc1be4eb2c3091f4c4aee`, BA #1. `docs/oracle/03_SFD.md` et `04_STRATEGIE_TESTS.md` | #21 7680096195 et 7684422675. Mesure de mission, copie et ressources déjà instrumentées. Aucun remplacement requis. Ventilation appariée au prochain contraste admissible. |
| M02 | PR #23 `m02/relay-mission-accounting-20261213` à `21635faefea59fbbbc2acf647ecfa38e48c311e2`, BA #5. `docs/oracle/m02/{03_SFD,04_STRATEGIE_TESTS}.md` | #21 7683041678, 7683924848, 7684456412. Six cas de référence et tentative déjà traités par le titulaire. Cas de restauration implicite d’outils sur doubles à réutiliser. C2 gelée. |
| M03 | PR #20 à `1b34431d843af8b2e2f3ef557f8ef040b0c5f01c`, BA #4. `m03/dev-pinned-read-status-20261213` passé de `d75c81f` à `5ac6625d9bc0ffaf7c59b736ffb55c1d2f10fbe7`. `docs/oracle/m03/{03_SFD,04_STRATEGIE_TESTS}.md` | #21 7680084322 et 7684606247. Valeur d’information prospective uniquement. Correction de provenance du veto de phase, journal primaire `9f47647f861dc38361530c347edf8abaad147952`. Ne pas invoquer les anciens PID non recoupés ni rejouer le veto. Le delta ajoute ce journal. |
| M04 | PR #24 à `8480f771924b92b7b098ba5fe3086d753c7c2e64`. `dev/m04-r3c-document-boundary-20261213` de `680394a` à `c44a597135655101aeab514f0b688d14c7f65b7a`. `docs/oracle/m04/BA_PREPARATION.md` | #21 7680149553, 7683051705 et 7684649444. Lecture de consultation inchangée, export synthétique consommé. Les définitions attachées à un ancien grant peuvent subsister sous le même nom. Le delta ajoute un témoin et son log, sans changement du lecteur. |
| M05 | PR #27 à `8c308fb9a99702019d884c518232641af0e45fe1`. `dev/m05-native-terminal-boundary-20261213` à `fb89b5c9115cdb3f7eb2195554c4b9a6e6983d03`. `docs/lot-09/05_M05_IPHONE_CONTRAT.md`, R13–20 et C22–23 | #21 7680164111, 7684560974 et 7684643435. Vue réelle préparée, assemblage `ce7e09d3c34effc2911538413b8a71acb1799d30` avec projection M04 `979100eaf07db4b9183ea510e83e01c0e26cbf1e`. Préparation partagée suspendue selon l’OWNER. Le sous-titre hors consultation reste PARK. |
| M06 | PR #28 `relay/m06-coverage-reuse-dev-20261213` à `8cdef1e3fff8317077a5b617c76e78245e83dfc8`, BA #7. `docs/oracle/m06/BA_L10_EXPERTISE.md` I7.a–h et `RECETTE.md` R8 | #21 7680123685, 7683044513 et 7684584608. Conserver F16, F24 et F29. Le lecteur concerné par le diff historique ne sert pas la consultation. Contrôler le contenu intégral des outils, les sessions neuves et le retour à B. |

L’orientation est REUSE → CONNECT → REPAIR → BUILD. Aucun septième jalon. Aucune branche des titulaires, aucun service, droit, système de mémoire, ordonnanceur, modèle ou déploiement n’a été modifié. Aucun message envoyé aux titulaires. Leurs propres travaux sur la bêta restent indépendants.
