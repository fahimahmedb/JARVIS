# L06 · le calcul libre ne peut pas adopter une autre question signée

**Vérifié en DEV : 1 test nouveau / 1 (1,011 s, code 0).** Candidat [M03 `5b567d2ac45deeb5a1583605740360382a9762d8`](https://github.com/fahimahmedb/JARVIS/blob/5b567d2ac45deeb5a1583605740360382a9762d8/dev/m03/SAME-QUESTION-AFTER-CALCULATION.md), [reçu](https://github.com/fahimahmedb/JARVIS/blob/5b567d2ac45deeb5a1583605740360382a9762d8/dev/m03/evidence/signed-question-after-calculation.synthetic.json) (blob `8099252b8d99f8e6a8e1b47289eb1e009803c422`). La [preuve initiale de question signée](L06-SIGNED-QUESTION-INDEPENDENT.md) est distincte et n’a pas été rejouée.

En DEV, 35 secondes d’**horloge simulée** s’écoulent entre deux transactions. Un écrivain distinct acquiert un verrou pendant l’intervalle. Avec une nouvelle transaction, la question source et le même droit de lecture rattachent les deux constats PASS/FAIL au reçu d’origine. Une autre question pourtant valable, le renouvellement de la question au même outil, une autre révision d’autorité ou la réutilisation de la transaction antérieure ne récupèrent pas ce calcul. L’autre question reste traitable **en tant que nouvelle question** sous sa signature. Aucune nouvelle lecture de source ; un seul bail et SQLite inchangée.

```sh
env -i HOME=/nonexistent TMPDIR=/tmp PATH=/usr/local/bin:/usr/bin:/bin LC_ALL=C.UTF-8 python3 -B -m unittest -v tests.test_m03_scoped_signed_question.SignedQuestionTest.test_scoped_question_cannot_be_substituted_after_unlocked_calculation
```

Dix blobs vérifiés contre Git dans la copie source (pas de réexécution des anciens tests) :

- `dev/m03/scoped_signed_question.py` / `182c30f6ffd11f18891f51f02b3f5a0658dc0906`
- `dev/m04/scoped_documentary_advice.py` / `2378b4b78bf0257fd79142e250e30245d2f04c9f`
- `dev/m04/authorized_decision_facts.py` / `22b6b21e393553aa2654086d5ab18ec29e543f97`
- `jarvis/authorized_advice_readback.py` / `75e6f0f9e0bb5b9aa3ba2a2a9d4965a4ab84f737`
- `jarvis/authorized_documents.py` / `c12e29d619c239959f2ade733850aeebfa712008`
- `jarvis/core.py` / `ec895071ccf0accc97dbad4aaf90a96f4baef173`
- `tests/test_m03_scoped_signed_question.py` / `d027c80d9f62e646079b289c1de050779c494683`
- `tests/test_m03_authorized_documents.py` / `535249382ab614edf4b49a1552da1b0fc52a3e79`
- `tests/test_m03_authorized_textual_profile.py` / `7172c64284dad280bc384fda523b25f57861b98b`
- `dev/m04/signed_advice_restart_fixture.py` / `c9ece567c42e111d83103321119c250b6e5bd29a`

**Limite.** Ce n’est ni 35 secondes mesurées de calcul, ni un verdict du modèle, ni une livraison. Le morceau réutilisable est la liaison question exacte → reçu → transaction fraîche. Le consommateur M02 doit ensuite vérifier la pertinence de l’avis indépendamment et M05 établir sa propre remise de bout en bout ; aucun hôte ou route n’a été touché. Réfutateur : un calcul antérieur est accepté après substitution de question pourtant signée, ou le calcul conserve le verrou d’écriture pendant l’intervalle.
