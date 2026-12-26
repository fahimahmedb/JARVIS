# L06 · proposition hors processus, pas de remise après trame perdue

**Vérifié en DEV : 1 test IPC nouveau / 1 (1,456 s, code 0).** Candidat [M03 `0b81877d4b520c2f47870ab1ca68f4a8d4dca6c3`](https://github.com/fahimahmedb/JARVIS/blob/0b81877d4b520c2f47870ab1ca68f4a8d4dca6c3/dev/m03/SCOPED-PROPOSAL-IPC.md), [reçu](https://github.com/fahimahmedb/JARVIS/blob/0b81877d4b520c2f47870ab1ca68f4a8d4dca6c3/dev/m03/evidence/scoped-proposal-ipc.synthetic.json) (blob `f746d20eeaea91dff80e277ec16e147ff0a82da0`). La [composition locale sans changement de processus](L06-SIGNED-PROPOSAL-COMPOSITION-INDEPENDENT.md) est une preuve distincte et n’a pas été rejouée.

Deux vrais programmes enfants reçoivent par pipe un sous-ensemble expurgé de faits. Le contrôleur parent conserve la question exacte et le reçu ; sa transaction n’est plus ouverte pendant cette préparation : une connexion indépendante prend un verrou. Le premier échange rend un avis non exécutable après nouveau contrôle local. Dans le second échange, le banc **jette volontairement une vraie réponse produite** ; ni sa livraison tardive, ni sa copie, ni la réponse d’un autre échange ne ressuscitent l’avis perdu. Aucun bail ni lecture de source nouvellement acquis ; reçu historique inchangé et toujours accessible sous droit. SQLite inchangée.

```sh
env -i HOME=/nonexistent TMPDIR=/tmp PATH=/usr/local/bin:/usr/bin:/bin LC_ALL=C.UTF-8 python3 -B -m unittest -v tests.test_m03_scoped_proposal_ipc
```

Treize blobs exacts vérifiés avant cette exécution indépendante :

- `dev/m03/scoped_proposal_ipc.py` / `de6c0d816120cad0625a9d508cfa44973aa1fcfd`
- `tests/test_m03_scoped_proposal_ipc.py` / `1838d3d6a8f5dcfe1ee8981b3626cdc0b65a2a77`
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

**Limite.** Disparition déterministe d’une trame dans le test, pas panne du parent ni redémarrage hôte. Les pipes bornent l’échange ; ils ne prouvent pas une isolation système complète ni une relance après redémarrage. Programme enfant fabriqué, aucun modèle, route ou appareil. Le reçu n’atteste ni exécution documentaire supplémentaire ni remise du conseil à l’utilisateur. Prochain maillon : revalidation du même échange dans une vraie composition admise et observations de son résultat, pas déploiement ou retry sur cette preuve.
