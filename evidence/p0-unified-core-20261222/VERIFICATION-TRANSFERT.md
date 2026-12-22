# Vérification de transfert — Livraison DEV locale P0.1–P0.4r (`59367f6c..36c53c60`)

- **Statut strict** : **`VERT DEV` local uniquement** (aucune fusion dans `main`, aucune modification de branche titulaire, aucun démarrage de P1, aucune ressource commune réservée, aucun ancien effet relancé).
- **Branche dédiée** : `dev/p0-unified-core-20261222`
- **Base `main` vérifiée** : `59367f6c6a3cadddf992d74905106cf8aca771a3`
- **Commit produit exact (`HEAD~1`)** : `36c53c60a00909a7ab0618d6eee3cff3776225c4` (reconstitué hors ligne depuis `jarvis-p01-p04r-offline-36c53c60.tar.gz`, arbre source strictement identique à `jarvis-p01-workcopy`)
- **Commit courant (`HEAD`)** : ajout exclusif de preuves sous `evidence/p0-unified-core-20261222/` (zéro modification de code ou de `ETAT.md`).

## 1. Intégrité et provenance

| Élément | Valeur vérifiée |
| --- | --- |
| Paquet hors ligne source | `jarvis-p01-p04r-offline-36c53c60.tar.gz` (`1 042 763` octets, 58 fichiers / 63 entrées tar) |
| SHA-256 paquet hors ligne | `61f59ea6771a46759a0540cce81ddd546153006bd2896ec7f74378efed4f07b7` (`sha256sum -c SHA256SUMS` : `58/58 OK`) |
| Snapshot arbre séparé (non poussé) | `jarvis-p04r-tree-36c53c60.tar.gz` (SHA-256 `0ca8bc766fc990efc97d649e90b0c561c63ecbe123e4c4aeb67fdc4a1319f79d`) |
| Chaîne des 5 commits produit | `0239995c` (P0.1) → `1f229abd` (P0.2) → `23529b69` (P0.3) → `784b46d3` (P0.4) → `36c53c60` (P0.4r) |
| Contrôle SHA-256 des reçus | `26` empreintes concordantes dans `RECEIPT-P0.1..P0.4R.md` (zéro écart) |
| Provenance des manifestes | `manifest.json` (`82` entrées P0.1), `manifest-p02.json` (`6` entrées : `deploy/oracle_stage.sh` et `deploy/oracle_m01_repair.sh` volontairement modifiés en P0.4r par le garde `exit 2` `I2`, les 4 autres identiques à `HEAD`), `manifest-p03.json` (`8/8` identiques à `HEAD`), `manifest-p04.json` (`1/1` `.gitignore` identique à `HEAD`) |
| Scan secrets avant publication | `0` jeton GitHub/clé privée/AWS/Bearer/secret ; `0` nom de fichier secret interdit |

## 2. Vérification exacte de la chaîne de tests et du passage `452 → P0.1`

| Étape | Journal brut | Résultat vérifié | Comparaison `controle_relais.py` |
| --- | --- | --- | --- |
| Base r1 (`59367f6c`) | `proofs/baseline-59367f6c.log` | `452` tests (`439` ok, `12` skipped, `1` error) : course non atomique sur `marker.read_text()` à `tests/test_m04_transport_boundaries.py:222` (`eof=True`). Note : `ISOLATED_SUMMARY` mentionne `copy_root=/home/antigravity/jarvis-p01-workcopy` (avant toute écriture P0.1). | `exit_code: 1` dans `ISOLATED_SUMMARY` (`.rc` absent) |
| Base r2 (`59367f6c`) | `proofs/base-59367f6c-r2.log` (`rc=0`) | `452` tests (`440` ok, `12` skipped) | Référence propre |
| P0.1 (`0239995c`) | `proofs/candidate-0239995c-r2.log` (`rc=0`) | `693` tests (`681` ok, `12` skipped) | `rc=2` (`A_VERIFIER` : exactement 2 tests `test_T10_*` renommés par PR `#140` — voir ci-dessous) ; `+243` ajoutés, `0` régression de statut, `0` nouveau skip, `0` skip retiré |
| P0.2 (`1f229abd`) | `proofs/candidate-p02.log` (`rc=0`) | `703` tests (`691` ok, `12` skipped) | `COMPARAISON_OK` (`+10`, `disparus=0`, `nouveaux_ignorés=0`) |
| P0.3 (`23529b69`) | `proofs/candidate-p03.log` (`rc=0`) | `708` tests (`696` ok, `12` skipped) | `COMPARAISON_OK` (`+5`, `disparus=0`, `nouveaux_ignorés=0`) |
| P0.4 r1 (`784b46d3`) | `proofs/candidate-p04.log` (`rc=1`) | `713` tests (`700` ok, `12` skipped, `1` timeout transitoire 20 s sur `test_pilot.test_live_scheduler_discovers_new_git_commit_and_stop`) | Conservé intact |
| P0.4 r2 (`784b46d3`) | `proofs/candidate-p04-r2.log` (`rc=0`) | `713` tests (`701` ok, `12` skipped) | `COMPARAISON_OK` (`+5`, `disparus=0`, `nouveaux_ignorés=0`) |
| P0.4r (`36c53c60`) | `proofs/candidate-p04r.log` (`rc=0`) | `714` tests (`702` ok, `12` skipped) | `COMPARAISON_OK` (`+1`, `disparus=0`, `nouveaux_ignorés=0`) |

Détail des 2 renommages `452 → P0.1` (provenance PR `#140`) :
- `test_core.CoreTests.test_T10_global_stop_durable_revokes_fence` → `test_core.CoreTests.test_T10_global_stop_quarantines_ambiguous_lease` (`ok`)
- `test_core.CoreTests.test_T10_project_stop_does_not_stop_others` → `test_core.CoreTests.test_T10_project_stop_quarantines_ambiguous_lease_without_stopping_others` (`ok`)
- `timing-check-v2-base.log` & `timing-check-v2-candidate.log` : `5/5 OK` séquentiellement sur les deux versions.

## 3. Preuves manquantes ou externes (signalées explicitement, non recréées)

1. **Fichiers `.rc` absents partout** (jamais écrits sur disque lors des exécutions historiques ; ne sont pas recréés) :
   - `baseline-59367f6c.rc` (`exit_code: 1` figure en revanche dans `ISOLATED_SUMMARY` de `proofs/baseline-59367f6c.log`).
   - `baseline-governance.rc`.
   - `controle-relais-p03.rc`, `controle-relais-p04.rc`, `controle-relais-p04r.rc` (seuls les `.log` `COMPARAISON_OK` existent).
2. **Journaux intermédiaires sans fichier dédié** :
   - Exécution ciblée `22/22 OK` citée dans `RECEIPT-P0.3.md` (couverte ultérieurement par `candidate-p03.log`).
   - Rejeu isolé `1,736 s` de `test_pilot` cité dans `RECEIPT-P0.4.md` (couvert ultérieurement par `candidate-p04-r2.log`).
3. **Fichiers historiques présents sur le disque local de la VM mais absents du tarball `36c53c60`** (joints séparément ici sous `historical-disk-only/` pour audit complet sans modifier le tarball historique) :
   - `base-59367f6c-clean.{log,rc,summary.json}`, `candidate-0239995c-clean.{log,rc,summary.json}`, `controle-relais-p01.{log,rc}`, `integrated-p01.log`, `integrated-governance.log`, `p01-diff.sha256`, `timing-check-{base,candidate}.log`.
4. **Patchs intermédiaires non dupliqués dans le tarball `36c53c60`** : `p01-59367f6c-to-0239995c.patch`, `p02/p03/p04` deltas/cumulatifs sont présents sur le disque local et intégralement reconstituables depuis les 5 commits `59367f6c..36c53c60` de la présente branche (et `patches/0001..0005` du tarball).
5. **Référence externe** : `RELAIS-JARVIS.md` provient de `fahimahmedb/JARVIS-recette` @ `d6e2650cc6c547608e9bb3287ac80367c157327d` (non dupliqué ici).

## 4. Limites impératives conservées

- **`VERT DEV` local uniquement** : ne vaut ni qualification native Hermès–Qwen (`12` tests natifs toujours ignorés : 9 registre + 3 worker), ni qualification M02/INT01–INT07, ni recette Oracle/iPhone physique, ni activation.
- **Quant** : aucune réactivation ; scripts historiques `deploy/oracle_{stage,m01_repair,m02_stage}.sh` retirés fail-closed (`exit 2`).
- **J1** : **`OUTCOME_UNKNOWN_NO_RESUBMIT`** maintenu (`JARVIS-recette` jobs `157208670063` / `157224220916`).
- **Revue** : `proofs/REVIEW-ADVERSARIAL-P01-P04.md` est une revue adversariale fraîche par sous-agent read-only dans la même session (**revue humaine/externe indépendante absente**). Mineurs `M2`/`M3`/`M5` laissés ouverts sans risque matériel DEV.
