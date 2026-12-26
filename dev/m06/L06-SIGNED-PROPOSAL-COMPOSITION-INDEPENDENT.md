# L06 · le contrôleur refuse l’avis qui ne correspond pas à la question signée

**Vérifié en DEV : 1 test de composition seul / 1 (1,432 s, code 0).** Candidat [M03 `453fdbc1b98caa1ebf153a67b7f0eef4632dda23`](https://github.com/fahimahmedb/JARVIS/blob/453fdbc1b98caa1ebf153a67b7f0eef4632dda23/dev/m03/M02-SIGNED-QUESTION-CONSUMPTION.md), [reçu](https://github.com/fahimahmedb/JARVIS/blob/453fdbc1b98caa1ebf153a67b7f0eef4632dda23/dev/m03/evidence/signed-question-m02-proposal.synthetic.json) (blob `b1df295cd562d089ebaa7c13b09bbeb73b382907`). La composition réutilise le consommateur M02 exact `4f5d18922114879c5fac4cc1e05819047c3ff5e9` ; aucun juge n’a inventé une meilleure réponse.

La question signée et le reçu natif donnent l’outil et les faits applicables **avant** d’examiner la proposition. Au retour, avec une transaction nouvelle, une proposition documentaire du banc n’est restituée que si l’action, l’outil, les citations et l’absence de prétention d’usage concordent ; le dernier contrôle de droit s’applique même après une validation positive. Une réponse manquante ou erronée ne déclenche pas la règle de secours. Le même reçu reste consultable séparément, SQLite inchangée, un bail et une tentative. Le parcours de blocage en cas de proposition absente, mauvais renvoi, mauvais outil, action hors cible, prétention d’usage ou retrait du droit après le contrôle est attesté par ce test.

```sh
env -i HOME=/nonexistent TMPDIR=/tmp PATH=/usr/local/bin:/usr/bin:/bin LC_ALL=C.UTF-8 python3 -B -m unittest -v tests.test_m03_scoped_signed_question.SignedQuestionTest.test_m02_checks_only_a_proposal_for_the_current_signed_question
```

Onze blobs exacts vérifiés avant cette exécution indépendante :

- `dev/m02/authorized_closed_advice.py` / `4f5d18922114879c5fac4cc1e05819047c3ff5e9`
- `dev/m03/scoped_signed_question.py` / `81db9eb1882a856adfa788f661a2c9829bcabe8d`
- `dev/m04/scoped_documentary_advice.py` / `2378b4b78bf0257fd79142e250e30245d2f04c9f`
- `dev/m04/authorized_decision_facts.py` / `22b6b21e393553aa2654086d5ab18ec29e543f97`
- `jarvis/authorized_advice_readback.py` / `75e6f0f9e0bb5b9aa3ba2a2a9d4965a4ab84f737`
- `jarvis/authorized_documents.py` / `c12e29d619c239959f2ade733850aeebfa712008`
- `jarvis/core.py` / `ec895071ccf0accc97dbad4aaf90a96f4baef173`
- `tests/test_m03_scoped_signed_question.py` / `7ed8c68851602f23de116458aab9d23793c48082`
- `tests/test_m03_authorized_documents.py` / `535249382ab614edf4b49a1552da1b0fc52a3e79`
- `tests/test_m03_authorized_textual_profile.py` / `7172c64284dad280bc384fda523b25f57861b98b`
- `dev/m04/signed_advice_restart_fixture.py` / `c9ece567c42e111d83103321119c250b6e5bd29a`

**Limite.** 37 secondes d’horloge simulée, proposition fabriquée, portée documentaire fermée : ce n’est ni une inférence Qwen, ni une correction de VITRAIL, ni une preuve de performance ou d’activation iPhone. Un modèle réel doit encore produire une proposition suffisamment étayée ; une sortie refusée ne peut pas être remplacée puis présentée comme une réussite du modèle. Consommateurs M02/M03 ; vérifier la frontière de rendu uniquement quand cette composition est réellement intégrée et autorisée. Oracle et réseau non touchés.
