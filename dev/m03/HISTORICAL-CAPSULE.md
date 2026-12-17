# Lot 06 : restitution historique immuable, hors file

Cette enveloppe permet de reprendre **les cinq réponses déjà produites**, sans rouvrir le dossier, redemander les droits ou inventer un identifiant de tâche. Elle lie les quatre artefacts expurgés du [manifeste](historical-capsule-pins.json) : le reçu manuel réel (7 documents, 18 références), le brief M04, le témoin Hermes à fournisseur simulé et la recette antérieure WebKit macOS.

Depuis un clone privé qui contient déjà les quatre objets Git épinglés :

```sh
python3 -I -S -B tools/m03_historical_capsule.py build-from-git --git-repo .
```

Pas de téléchargement, ni lecture de fichiers de travail. S'il manque un blob, la commande s'arrête sans émettre d'enveloppe. Ajouter `--publish-dir "$REPERTOIRE_PRIVE"` seulement pour l’enregistrer localement : une seule entrée, fichier privé, atomique et réutilisable ; une entrée avec des octets différents sous le même nom est refusée et jamais écrasée. Le mode `build --manual ... --brief ... --hermes ... --webkit ...` accepte les mêmes quatre fichiers indépendamment acquis et contrôlés. Les bits de fraîcheur et de transition restent bloqués.

```sh
python3 -I -S -B tools/m03_historical_capsule.py read \
  --capsule "$CAPSULE" \
  --expected-capsule-sha256 45349671c5e8bb22a24e06c1906e2eb57429df215b98b50bdfe4618d549346c7 \
  --brief-only
```

Cette relecture ne touche pas SQLite ou la file. Elle rend les cinq réponses historiques d’origine, aux mêmes octets. L’empreinte est celle de cette enveloppe précise ; le consommateur doit la retenir séparément. `workflow_transition=null`, `authority_granted=false` et pas d’identité de tâche. Cela ne prouve ni disponibilité, ni STOP courant, ni nouvelle lecture, ni appel d’outil du vrai Qwen, ni remise sur iPhone.

[Capsule effectivement produite](evidence/l06-history-capsule.redacted.json). **8 tests passés** sur les quatre livrables expurgés exacts et le renderer M05 épinglé : deux écritures concurrentes n’en produisent qu’une ; un brief modifié et re-scellé, un fichier concurrent différent, un objet Git absent ou une mauvaise empreinte sont refusés ; des fichiers de travail changés ne sont jamais une source. La sortie relue a reproduit la page M05 au même octet. Le cas « publication absente » de M05 reproduit lui aussi sa page sans ancien résultat. Ce test n’a pas relancé WebKit, Oracle, un modèle, la lecture du dossier ou le service.

Pour reproduire la recette de test, déposer les quatre fichiers sous les noms `manual.json`, `brief.json`, `hermes.json`, `webkit.json` dans le dossier `JARVIS_M03_CAPSULE_INPUTS`. Déposer les cinq fichiers renderer/HTML du manifeste (avec leurs basenames) dans `JARVIS_M03_CAPSULE_RENDERER_INPUTS`. Puis :

```sh
python3 -B -m unittest -v tests.test_m03_historical_capsule
```
