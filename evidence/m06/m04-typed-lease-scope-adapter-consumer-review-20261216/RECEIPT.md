# M06 — revue consommatrice du candidat M04 typed LeaseScope adapter

Date : 2026-12-16

**Disposition :** `PASS_SCOPE_M04_TYPED_SCOPE_ADAPTER_FAIL_CLOSED_LATCH` / `FINDING_SCOPE_IS_STRUCTURAL_TRUSTED_CALLER_PRECONDITION` / `FINDING_CALLBACK_PROVENANCE_NOT_BOUND_TO_LEASE_SCOPE` / `BLOCK_TEST_EXECUTION_AND_MAIN_INTEGRATION` / `PARK_NATIVE_M06_BINDER_AND_RUNTIME` / `NO_REPLAY`.

## Canon et identité du candidat

- Base exacte : main `894ee86dda7fe4d1d0f1e86893a7b74f097da100`; ETAT blob `eecdd2bac1930f16322747f3c2f1d73649492eec`; MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- Candidat M04 : branche `m04/typed-lease-scope-consumer-20261216` @ `a4faa62ba15fad205c26be8bf4367b36fd012a66`.
- `jarvis/m04_controller.py` blob `9360be18e89ffbdc72eb73b3ca3e45672d37e1f8`; `tests/test_m04_controller.py` blob `b0eef8274c1c8f4f2e206e87b5a0c35bd94d4861`.
- Comparaison au main courant : 2 commits ahead / 65 behind ; base de divergence `f6072ba3f8988afeba12537ef7afd7a7619f1a74`. Les seuls fichiers changés sont le contrôleur M04 et son fichier de tests. Pas de reçu d'exécution/terminal dans cette branche ; aucune exécution de test n'est revendiquée.
- Contrôleur M04 courant sur main au relevé : blob `044a820bccb84ff87db9744c21e6953feddf1538`, sans `guarded_document_controller_from_lease_scope`. Le candidat n'est pas intégré.

## Contrat effectivement implémenté

- Le candidat ajoute `_M03LeaseScope(Protocol)` et `guarded_document_controller_from_lease_scope(lease_scope)`.
- Le wrapper lit `lease_scope.project` et `lease_scope.is_running`, exige un projet de type str égal à `grant.project` et un callback callable, puis délègue au contrôleur existant.
- Le contrôleur conserve le latch sticky : une observation false/exception révoque définitivement le reader, même si le callback redevient true. Les tests ajoutés couvrent ce comportement et le refus d'un projet différent ou d'un scope malformé avant création du child.
- Le docstring précise que le caller doit obtenir l'objet auprès du M03 `Store.scope_for_lease()`. C'est une précondition de confiance du caller, pas une authentification réalisée par le wrapper.

## Challenge matériel

- Le `Protocol` est structurel ; le wrapper ne vérifie pas le type exact M03 `LeaseScope`, ne lit pas `is_running.__self__), ne compare pas `scope._store) au Store du Supervisor et ne valide pas task id, owner, génération, lease exacte ou snapshot du grant.
- Le test `test_m03_lease_scope_adapter_binds_project_and_revokes` utilise explicitement `SimpleNamespace(project=..., is_running=lambda: state[0])`. Cela démontre que le candidat accepte un scope synthétique et un callback lambda, pas seulement le vrai objet M03.
- Le test négatif refuse un scope d'un autre projet, un callback absent et un objet nu. Il ne teste pas un callback provenant d'un LeaseScope P1 avec un objet structural déclarant P2 et un grant P2 ; ce raccord reste caller-trusted.
- Le candidat améliore donc le contrat d'interface par rapport au callback nu, mais ne prouve pas l'authenticité/provenance du callback. Ce n'est pas un défaut si M04 assume explicitement un caller de confiance ; ce n'est pas une barrière contre un mauvais raccord du caller.
- Le helper strict déjà présent sur la branche M04 `controller-owned-registry-cas-composition` (`m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034`) contrôle davantage : type exact LeaseScope, Store identique, projet, task id, owner et génération. Son reçu garde cependant `BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY` à cause du mismatch entre témoin exécuté et témoin commité ; le reçu M06 antérieur blob `f1b5d4b89cd1b3847e6c909f30ac43b3e5af5710` l'a déjà consommé sans rejouer les assertions.
- Le prototype R07 bound-lease-scope 11/11 (`support/r07-bound-lease-scope-project-guard-20261216` @ `32c85ab32a059496ad0854755f55494dcd762d9f`) est distinct : il définit `proposed_m04_guard` dans son witness et n'est pas ce code M04. Son reçu montre lui-même qu'un LeaseScope forgé avec Store always-active passe et qu'un autre snapshot du même projet passe. Ne pas fusionner les résultats de ces branches.

## Limites et décision M06

- `PASS_SCOPE_M04_TYPED_SCOPE_ADAPTER_FAIL_CLOSED_LATCH` uniquement pour la forme du wrapper et le latch ; le fichier de test est ajouté, mais aucun terminal ne prouve son exécution.
- `FINDING_SCOPE_IS_STRUCTURAL_TRUSTED_CALLER_PRECONDITION` et `FINDING_CALLBACK_PROVENANCE_NOT_BOUND_TO_LEASE_SCOPE` conservés.
- `Supervisor.cycle()` n'est pas démontré comme appelant ce wrapper ; pas de composition M03→M04→Hermes→binder M06 dans un checkout intégré.
- Pas de vrai Store M03 dans les tests ajoutés, pas de test du callback réellement lié au même Store, pas de package maintenu exécuté, pas de binder M06/Hermes natif, modèle, réseau, credential, projet réel, Oracle, Quant, runtime, iPhone ou endurance.
- `request origin`, `objective_version`, provenance du grant et thread model runtime restent UNKNOWN. C2 `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK` inchangés.

## Prochaine action

M04 OWNER choisit un seul contrat déjà présent : (1) garder le wrapper structural et assumer explicitement que seul un caller trusted peut fournir le vrai LeaseScope ; ou (2) réutiliser le helper strict existant après correction de la custody du témoin. Ne pas créer un troisième adaptateur. Dans les deux cas, exécuter les tests maintenus sur checkout exact, conserver les octets du témoin réellement exécuté et le terminal, puis faire consommer les nouveaux blobs par M06 sans rejouer les tests déjà effectués. M03 garde séparément le callsite `Supervisor.cycle()` et la provenance/origine/version du grant.

**Effets de cette revue :** aucun test exécuté par M06, aucun code source modifié, aucun main/ETAT/PR/rebase/merge/activation, aucun droit ou STOP modifié.
