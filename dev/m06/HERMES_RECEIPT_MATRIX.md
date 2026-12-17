# M06 — ne pas confondre deux essais réussis avec un essai combiné

- [Texte réel sur Oracle ARM](https://github.com/fahimahmedb/JARVIS/blob/6d2a08df3c0e3a35c9cb7cff09901c79462a8520/dev/hermes-user-kit/oracle-arm-text-canary-20261217.json) : vrai Qwen, un appel, aucun outil.
- [Tour d’outil du vrai Hermes avec fournisseur simulé](https://github.com/fahimahmedb/JARVIS/blob/5794006af6e647742ccf53699a61725dcb6cec81/dev/hermes-user-kit/native-tool-mock-causal-20261217.json) : deux cas positifs distincts. La réponse du double est reconstruite à partir du message outil effectivement reçu. Le contrôle négatif est déclaré refusé ; le motif précis n’est pas épinglé par ce reçu. Aucun Qwen lancé dans cet essai.

Le vérificateur utilise les deux **reçus expurgés**, pas le runtime. Les scopes,
commits exacts, nombres de tours, contre-épreuves, et empreintes des fichiers
sont contrôlés. Les observations déclarées restent des observations rapportées,
pas une réexécution des journaux bruts. **Deux essais séparés ne qualifient
ni un appel d’outil avec le vrai modèle dans une même tentative, ni la production.**

~~~sh
python3 -B -S -m dev.m06.hermes_evidence_matrix \
  --text texte.json --text-sha256 d3a65bcf7b260b932964c96989d9735a6c206900885569175450c32b71a6aa32 \
  --mock outil-simulé.json --mock-sha256 9d93093ffe29d536fc9538ec547130e44935633a6ce5430b81fe56dec3d56893
~~~

Résultat sur les deux blobs exacts : `PINNED_SCOPES_CONSISTENT`. Quatre tests
sur les formes synthétiques passent ; ils éprouvent un mauvais pin, une
inversion des sources, un commit différent, une seconde trace identique, la
causalité simulée manquante et le contrôle négatif non attesté. Ce diagnostic
ne démarre rien et ne change aucun droit.
