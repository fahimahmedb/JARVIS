# L06 · une question signée limite l’avis, elle ne donne aucun droit de lire

**Vérifié en DEV, 1 test / 1 (0,906 s, code 0).** Candidat [M03 `9dc8d08944a906439d57ea61a9d8f42ddd449508`](https://github.com/fahimahmedb/JARVIS/blob/9dc8d08944a906439d57ea61a9d8f42ddd449508/dev/m03/SIGNED-SCOPED-QUESTION.md) et [reçu](https://github.com/fahimahmedb/JARVIS/blob/9dc8d08944a906439d57ea61a9d8f42ddd449508/dev/m03/evidence/signed-scoped-question.synthetic.json) (blob `870b83faeaae8ad458c97a824d997edd8129e5db`). La preuve porte sur la question explicite auprès du contrôleur actuel, pas sur le réveil ni sur un vrai destinataire. Ce lot ne réexécute pas la preuve d’audience précédente.

Avec la question propriétaire du bon outil et **le même acte de lecture destinataire** authentifié, la vue renvoie exclusivement les deux résultats de test contradictoires pour `git.source` (PASS et FAIL), n’infère aucun usage et n’ouvre pas le stock retiré. Quand la lecture est renouvelée, le reçu reste valide sous la nouvelle lecture mais **l’avis antérieur est masqué** : l’autorisation ciblée n’est pas transférée. Une question seule n’est pas un droit de lecture. Mauvaise audience, autre demande/reçu, autre signataire, arrêt de garde ou expiration après calcul ne rendent pas l’avis. Une prise, une tentative, SQLite inchangée.

```sh
env -i HOME=/nonexistent TMPDIR=/tmp PATH=/usr/local/bin:/usr/bin:/bin LC_ALL=C.UTF-8 python3 -B -m unittest -v tests.test_m03_scoped_signed_question
```

Dix blobs Git exacts vérifiés avant le test autonome :

- `dev/m03/scoped_signed_question.py` / `82507342b3759bf3fdea6e8a101f40ad7f1f1d18`
- `dev/m04/scoped_documentary_advice.py` / `2378b4b78bf0257fd79142e250e30245d2f04c9f`
- `dev/m04/authorized_decision_facts.py` / `22b6b21e393553aa2654086d5ab18ec29e543f97`
- `jarvis/authorized_advice_readback.py` / `75e6f0f9e0bb5b9aa3ba2a2a9d4965a4ab84f737`
- `jarvis/authorized_documents.py` / `c12e29d619c239959f2ade733850aeebfa712008`
- `jarvis/core.py` / `ec895071ccf0accc97dbad4aaf90a96f4baef173`
- `tests/test_m03_scoped_signed_question.py` / `321f20f6f70ce9b92a70c998c2c28199ed3fbd68`
- `tests/test_m03_authorized_documents.py` / `535249382ab614edf4b49a1552da1b0fc52a3e79`
- `tests/test_m03_authorized_textual_profile.py` / `7172c64284dad280bc384fda523b25f57861b98b`
- `dev/m04/signed_advice_restart_fixture.py` / `c9ece567c42e111d83103321119c250b6e5bd29a`

**Limite de remise (M03/M04 puis M05).** Le test emploie deux signataires Ed25519 fictifs et une interface privée de DEV, pas un signataire ou ingress de production. L’avis n’est pas une preuve d’exécution, d’usage, de jugement de modèle, ou de canal iPhone. Avant toute consommation, vérifier que le vrai canal admis produit cette autorisation côté serveur et que la dernière frontière ne la recrée pas à partir d’un champ d’interface arbitraire. Rien n’a été envoyé, déployé, autorisé ou modifié hors fixtures.
