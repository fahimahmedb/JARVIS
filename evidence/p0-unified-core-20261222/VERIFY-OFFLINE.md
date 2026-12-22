# Paquet Git hors ligne — JARVIS P0.1–P0.4r (`36c53c60`)

Export local **sans push GitHub**, construit depuis `/home/antigravity/jarvis-p01-workcopy` (`integration/p0-unified-core`).

- **Base `main`** : `59367f6c6a3cadddf992d74905106cf8aca771a3`
- **Commits inclus (5)** :
  - `0239995c` — P0.1 (`693` tests, `681` OK, `12` SKIPPED)
  - `1f229abd` — P0.2 (`703` tests, `691` OK, `12` SKIPPED)
  - `23529b69` — P0.3 (`708` tests, `696` OK, `12` SKIPPED)
  - `784b46d3` — P0.4 (`713` tests, `701` OK, `12` SKIPPED ; r1 timeout transitoire conservé)
  - `36c53c60` — P0.4r (fermeture constats de revue adversariale `I1–I5`, `M1`, `M4`, `M6` ; `714` tests, `702` OK, `12` SKIPPED)
- **Limite clone superficiel** : les dépôts locaux sont `shallow=true` à `c6db823e0d81d625f02af6b4caa8f1d886eff4b9`. Le bundle requiert un clone contenant `59367f6c`.
- **Snapshot autonome séparé** : `jarvis-p04r-tree-36c53c60.tar.gz` (SHA-256 `0ca8bc766fc990efc97d649e90b0c561c63ecbe123e4c4aeb67fdc4a1319f79d`).
- **Portée de la revue** : `proofs/REVIEW-ADVERSARIAL-P01-P04.md` est une revue adversariale fraîche par sous-agent read-only isolé dans la même session (non équivalente à une revue humaine/externe).
- **Limites** : `VERT DEV` local isolé uniquement (12 skips Hermès natifs, ni Qwen, ni Oracle, ni iPhone, ni push). `OUTCOME_UNKNOWN_NO_RESUBMIT` maintenu sur J1 (`157208670063`/`157224220916`).

## Vérification hors ligne

```bash
sha256sum -c SHA256SUMS
git -C /chemin/vers/clone-main bundle verify "$PWD/bundles/jarvis-p01-p04r-59367f6c..36c53c60.bundle"
git -C /chemin/vers/clone-main fetch "$PWD/bundles/jarvis-p01-p04r-59367f6c..36c53c60.bundle" \
  refs/heads/integration/p0-unified-core:refs/heads/integration/p0-unified-core
git -C /chemin/vers/clone-main checkout integration/p0-unified-core
git -C /chemin/vers/clone-main rev-parse HEAD   # attendu: 36c53c60a00909a7ab0618d6eee3cff3776225c4
python3 -I -B /chemin/vers/clone-main/tools/check_governance.py
python3 -I -B proofs/controle_relais.py proofs/candidate-p04-r2.log proofs/candidate-p04r.log --base-rc 0 --candidate-rc 0
```
