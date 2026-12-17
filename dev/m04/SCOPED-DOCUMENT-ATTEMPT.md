# Rattacher la preuve documentaire DEV à une tentative
Le worker qui possède déjà le bail peut appeler `run_document_attempt` **dans son callback**, après avoir validé le ticket avec son propre contrôleur. Les trois champs du contexte proviennent du bail et du ticket ; le lecteur et le fournisseur simulé ne les choisissent pas. L’API fabrique une nouvelle fiche synthétique, exécute [le vrai AIAgent avec le vrai lecteur documentaire](NATIVE-DOCUMENT-AGENT.md) et ne forme le reçu qu’après validation de la réponse par rapport à cette fiche.

```python
from dev.m04.scoped_document_attempt import run_document_attempt, check
proof = run_document_attempt(native, AIAgent, private_scope,
    task_id=lease["id"], generation=lease["generation"],
    ticket_sha256=verified_redacted_ticket_sha256, observed_count=8)
# Conserver le pin dans le contexte privé contrôlé de la tentative, pas dans la pièce.
pin = proof["receipt_sha256"]
check(proof, task_id=lease["id"], generation=lease["generation"],
      ticket_sha256=verified_redacted_ticket_sha256, expected_receipt_sha256=pin)
```

Le reçu n’inclut ni octets source, ni témoin synthétique, ni chemin. Il lie l’identité du ticket, la génération, l’empreinte de la fiche et celle de la réponse vérifiée dans ce processus. Une API de lecture mobile n’a pas à exposer ces identifiants. Le hash n’est pas une signature ; le vérificateur doit recevoir son pin de référence par le contexte de confiance, pas depuis une soumission libre. Seule la file peut confirmer l’identité du worker, la possession actuelle du bail et sa finalisation. L’API M04 ne crée ni ne termine aucune tâche.

**Exécuté :** sur le banc DEV de deux tours avec fournisseur simulé, une tentative fictive en génération 1 a donné 8 en ligne 3, avec les deux empreintes et le pin du résultat ; présenter ce reçu comme celui de la génération 2 a échoué. Les trois tests de contrat couvrent également un ticket ou une tâche différente, un booléen à la place du numéro de génération et un résultat modifié/re-haché. [Sortie du rejeu](evidence/native-document-attempt-local.json). Aucun Store réel, Oracle ou Qwen dans cette exécution. Le premier raccord au Store détaché appartient au pilote M01/M03.

Pour rejouer, ajouter `--check-fixture-attempt` à la commande du [banc autonome de test](NATIVE-DOCUMENT-AGENT.md), puis `python3 -B -m unittest -v dev.m04.test_scoped_document_attempt`.
