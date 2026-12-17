# M05/R07 · décision documentaire et justification au même reçu

Mandat actualisé [`eec852a`](https://github.com/fahimahmedb/JARVIS/blob/eec852a9579c343bd26b391ebfaa1d9864e9fd73/docs/JARVIS-Realignement-Agents-2026-12-17.md#m05). Deux travailleurs fictifs M04 quittent leurs processus et leurs sources Git de fixture sont supprimées. Le lecteur privé M03 réouvre réellement le même résultat par signature, dans le fence de remise de M05. Il recroise le bail et le reçu SQLite, puis ouvre l’avis M04 de cette demande. M05 ne recompose pas un avis à partir des 7 pièces, 19 recherches et 3 occurrences.

| Même recomptage, preuve indépendante différente | Restitution M05 |
|---|---|
| Le test consigne un résultat positif | Vérifier l’usage de `git.source` sur une demande autorisée. Une justification (le PASS attesté). |
| Une contre-preuve consigne un résultat négatif distinct | S’abstenir de conclure, réconcilier la contradiction. Deux justifications bornées (le PASS et le FAIL). |
| Compagnon absent, ancien ou replacé par celui d’une autre demande | Les seuls faits encore autorisés ; avis indisponible. |
| Droit retiré après préparation ou STOP actif | Écran neutre, même sans zéro déduit ni renvoi. |

Les renvois dans l’HTML ciblent chacun un seul constat public déjà revalidé par `resolve_citation` du même résultat et du même fence. Le témoin E03:2 PASS sert les deux avis ; E04:1 FAIL n’existe que dans la contradiction et est refusé pour le nominal. Ce ne sont ni des liens vers le corpus ni des chemins internes. Le résolveur n’est jamais conservé pour un futur clic. La réouverture après STOP→RESUME ne réactive pas un conseil ancien : seule une lecture de faits encore autorisée est possible. Le vrai zéro reste visible si autorisé. Une remise locale dont l’acquittement est incertain n’est ni répétée ni resservie automatiquement. Aucun effet de la vue sur la file.

- Sources exactes : [API M03](https://github.com/fahimahmedb/JARVIS/blob/f5f1f7c2122d5f564f838785f766c9154e055307/jarvis/authorized_advice_readback.py), [preuve et sélection M04](https://github.com/fahimahmedb/JARVIS/blob/0e976bdc2f500710ff7e299ac2d656acb5b62c27/dev/m04/evidence/signed-advice-citations.synthetic.json). Le [jugement M02/Hermes simulé](https://github.com/fahimahmedb/JARVIS/blob/f657d36a9c42d739331357e562a88b0fae5f0425/dev/m02/L06-SIGNED-NATIVE-DECISION.md) confirme séparément la divergence à compteurs identiques ; il ne constitue pas un jugement durable relu du même reçu dans ce lot M05. L’interface dit **avis documentaire M04**, pas avis de Qwen, statut live ni compétence attestée.
- Exécuté ici : **8/8** sur l’assemblage réel de fixture, **11/11** régressions du frame, puis **6 configurations** WebKit Mac sur les exacts quatre HTML (320/393/430, zoom 100/200 %). L’accès historique Safari n’a pas été rejoué. Aucun appareil iOS ni route privée réelle, aucune installation, aucun coût, aucun modèle ou changement de STOP réel. 
- Prochain consommateur : M06 pour la contre-vérification de remise, M01 pour le raccord au cadre OS déjà éprouvé, puis le gateway privé uniquement au périmètre explicitement admis. Un iPhone absent ne bloque pas la file.

## Rejeu hors réseau

Depuis des objets déjà disponibles dans une copie DEV du dépôt (aucun fetch). `work` est une arborescence temporaire privée, exclusivement pour fixtures fictives :

```sh
work=$(mktemp -d)
git archive f5f1f7c2122d5f564f838785f766c9154e055307 \
  jarvis/core.py \
  jarvis/supervisor.py \
  jarvis/authorized_documents.py \
  jarvis/daemon.py \
  dev/m01/document_ed25519.py \
  tests/test_m03_authorized_documents.py \
  jarvis/__main__.py \
  dev/m04/bound_advice_checkpoint.py \
  dev/m04/bound_tool_advice.py \
  dev/m04/bound_tool_advice_fixture.py \
  dev/m04/git_document_fixture.py \
  dev/m04/l06_representative_fixture.py \
  dev/m04/run_dossier.py \
  dev/m04/owner_scenario.py \
  dev/m04/evidence_synthesis.py \
  dev/m04/l06_review_answer.py \
  dev/m04/document_brief.py \
  jarvis/__init__.py \
  jarvis/authorized_document_reader.py \
  jarvis/memory.py \
  jarvis/model.py \
  jarvis/m04_dossier.py \
  jarvis/m04_plan.py \
  jarvis/m04_comparison.py \
  jarvis/m04_findings.py \
  jarvis/owner_document.py \
  jarvis/github_document.py \
  dev/m04/signed_advice_restart_fixture.py \
  jarvis/hermes_document.py \
  jarvis/authorized_advice_readback.py | tar -xf - -C "$work"
git archive dot/m05-r07-native-readback-20261217 \
  dev/m05/lease-readback/documentary_advice_view.py \
  dev/m05/lease-readback/native_release.py \
  dev/m05/lease-readback/render_lease_document_check.py \
  dev/m05/lease-readback/test_authorized_advice_view.py \
  dev/m05/lease-readback/test_native_release.py \
  dev/m05/lease-readback/webkit_authorized_advice.js \
  dev/m05/mobile_readback_response.py | tar -xf - -C "$work"
(cd "$work" && PYTHONDONTWRITEBYTECODE=1 python3 -B dev/m05/lease-readback/test_authorized_advice_view.py --webkit-input)
```

Le JSON émis sur stdout est uniquement la fixture HTML de recette, pas un format d’API publique. Pour le contrôle facultatif de cette nouvelle vue dans le bac WebKit macOS, transmettre ce JSON à `/usr/bin/osascript -l JavaScript dev/m05/lease-readback/webkit_authorized_advice.js` sans accès à un profil Safari. Le script ne qualifie pas iOS.

## Dernier relais DEV prouvé : un processus destinataire distinct

Le même cadre contenant les deux constats justifiés franchit une paire AF_UNIX/SOCK_SEQPACKET **anonyme** : le script M01 épinglé reçoit seulement son descripteur hérité, vérifie la trame complète, compare le corps octet pour octet et observe EOF sans seconde trame. Retrait après préparation : ce même destinataire reçoit exactement le neutre. Issue sans acquittement : **UNKNOWN**, jamais de nouvel envoi. Un seul dépôt non bloquant sous contrôle ; file inchangée. Aucun bind, adresse, port, listener ni accès iPhone. Cette preuve interprocessus ne qualifie pas une route réseau.

Pour ce prolongement, ajouter ces trois fichiers à la recette ci-dessus :

```sh
git archive dot/m05-r07-native-readback-20261217 dev/m05/lease-readback/test_advice_socketpair.py | tar -xf - -C "$work"
git archive 7622726dd4aa34a5d7251046cb5c95171d433a28 \
  dev/m01/document-worker-closure/unix-handoff/single_send.py \
  dev/m01/document-worker-closure/unix-handoff/test_handoff.py | tar -xf - -C "$work"
(cd "$work" && PYTHONDONTWRITEBYTECODE=1 python3 -B dev/m05/lease-readback/test_advice_socketpair.py dev/m01/document-worker-closure/unix-handoff)
```

[Contre-épreuve commune M03/M04](https://github.com/fahimahmedb/JARVIS/blob/b3dd5ec57198aab6f0d15e2c54fa57d00ab89797/dev/m04/evidence/m03-decisive-citation.synthetic.json) : nominal et copie du même journal gardent un seul PASS ; contradiction ajoute un FAIL distinct. Elle ne contient pas d’appel au modèle et ne convient pas comme preuve d’un jugement M02 durable.
