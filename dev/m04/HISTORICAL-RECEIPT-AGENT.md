# Première réponse du vrai agent Hermes à partir du reçu documentaire réel expurgé

**Question posée :** combien de documents et de références la lecture manuelle du lot 06 a-t-elle comptés ?

**Réponse effectivement rendue par Hermes : 7 documents et 18 références**, rubrique « Comptages du reçu ». Ces nombres n’étaient pas fournis dans la question. Dans le même processus, le premier tour a demandé le document au vrai lecteur M04 ; le deuxième a reçu la page et la réponse a été construite sur les comptages du reçu. Le fournisseur d’inférence reste **un double déterministe** : il a lu le résultat du lecteur, pas exécuté Qwen.

L’entrée admise est exclusivement le [reçu M03/M06 déjà expurgé](https://github.com/fahimahmedb/JARVIS/blob/ec2c11fc890ce5876ba882a8d6c22b2916c5426c/dev/m03/evidence/l06-manual-real-report.redacted.json) au commit, blob et SHA-256 épinglés. La validation porte sur ses octets exacts et sur son empreinte canonique indépendante. Un autre fichier, y compris un JSON qui contient les bons totaux, ne passe pas. Aucun des sept documents sources n’est consulté. Le reçu de démonstration expose uniquement un comptage, l’origine de ce comptage, sa limite et l’état de l’outil ; pas de texte métier privé, de hash du corpus ou de chemin dans la réponse affichable.

[Reçu de cette exécution](evidence/native-document-historical-receipt.json). La branche comporte aussi un [parcours testé avec une pièce synthétique changeante](NATIVE-DOCUMENT-AGENT.md) et un [contrat de rattachement à une tentative](SCOPED-DOCUMENT-ATTEMPT.md). Ils sont différents de cette évaluation d’un seul document dérivé.

### Rejeu

Ajouter à la commande du [banc Hermes](NATIVE-DOCUMENT-AGENT.md) :

```sh
--historical-redacted-receipt "$M04_L06_RECEIPT"
```

L’option attend la copie exacte du fichier expurgé qui se trouve au commit indiqué : elle ne contacte aucun service pour le charger. Les fichiers sources originaux ne sont ni nécessaires ni acceptés. **Vérifié :** deux tours du vrai agent, une lecture du seul reçu, retrait de l’outil, zéro pièce originale, zéro appel d’un modèle réel et zéro exécution de service. Les 43 tests M04 sélectionnés (dont les tests de contexte et les deux nouveaux cas du reçu historique) passent dans le même environnement de test, avant le lancement effectif du processus Hermes.

**Portée métier :** ces nombres décrivent le travail manuel déjà consigné. Ils n’établissent pas que le modèle comprend le dossier, que Hermes a relu sept documents aujourd’hui ou qu’une demande réelle du service a été exécutée.
