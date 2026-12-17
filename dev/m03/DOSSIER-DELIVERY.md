# Dossier hors ligne : une prise en charge, une remise, un résultat relisible

Cette voie locale complète la [lecture indépendante M04–M03–M06](MANUAL_REVIEW_HANDOFF.md). Elle enregistre un identifiant de demande et le résultat vérifié, sans installer un service et sans modifier la file native. Le rapport d'origine reste intact : mêmes empreintes, mêmes bornes, aucune citation brute et pas de qualification métier.

## Utilisation

Le répertoire d’état doit être privé (droits `0700`), sous un répertoire local dont l’opérateur contrôle l’accès. Il contiendra une base SQLite privée, pas les documents, le plan brut ou le chemin de la capture. Python standard et Git déjà installé suffisent. Exemple pour **une capture locale déjà autorisée** des sept pièces :

```sh
STATE="$HOME/.jarvis-dossiers"
PIN=81b6542546b6537788abda0eed4bea2649184db25ea0e5428b5a41814cb413b5
REQ=L06-premiere-lecture

python3 -B -m jarvis.m03_dossier_delivery --state-dir "$STATE" run \
  --request-id "$REQ" --plan dev/m04/plans/L06-capture-f4c015a.json \
  --expected-plan-sha256 "$PIN" --capture "$CAPTURE_AUTORISEE"

python3 -B -m jarvis.m03_dossier_delivery --state-dir "$STATE" readback \
  --request-id "$REQ" --expected-plan-sha256 "$PIN"
```

Le mode local Git se choisit avec `--repo-root` pour un plan `LOCAL_MAIN_ONLY`. Ajouter à `readback` l’option `--expected-delivery-sha256` quand l’empreinte de la remise a déjà été obtenue d’une source fiable. `readback` n’a besoin ni du dossier, ni du fichier du plan. Si le résultat a déjà été produit, la relance de `run` à l’identique ne crée pas une deuxième remise ; une demande portant sur un autre plan exige un autre identifiant. Les empreintes permettent de vérifier que la remise relue est bien celle attendue ; elles n’authentifient pas un auteur.

```sh
python3 -B -m jarvis.m03_dossier_delivery --state-dir "$STATE" status --request-id "$REQ"
python3 -B -m jarvis.m03_dossier_delivery --state-dir "$STATE" stop
python3 -B -m jarvis.m03_dossier_delivery --state-dir "$STATE" resume
```

- **Coupure avant la remise** : `status` affiche `INTERRUPTED_NO_RESULT`; le même `run` peut recommencer la lecture pure et enregistrer une seule remise. Pas d’effet externe à rejouer.
- **Coupure après la remise** : relire sans accéder au dossier via `readback`.
- **STOP** : rejette les nouvelles lectures et restitutions. Une lecture déjà en cours peut terminer localement, mais ne peut pas produire de remise si un STOP est passé avant l’enregistrement, même suivi immédiatement de RESUME. L’arrêt est conservé après redémarrage. Cette voie ne change pas le STOP de production.
- **Lecture refusée** : sortie 2, rien sur la sortie standard et aucun résultat déclaré. Une seconde tentative avec le même identifiant reste à la main de l’opérateur.
- **Résultat relu** : il reste historique pour la même demande, pas une preuve de fraîcheur. Une indisponibilité actuelle des sources n’annule pas une remise ancienne et n’est pas assimilée à une nouvelle observation.

## Recette réalisée

```sh
python3 -B -m unittest -v dev.m03.test_dossier_delivery \
  dev.m03.test_manual_handoff dev.m03.test_manual_review_chain tests.test_m06_literal_archive
```

**22 tests réussis, dont 11 nouveaux cas de remise persistante.** Les tests ont notamment coupé un véritable processus Python après enregistrement de sa tentative, relancé avec le même identifiant, relu le résultat dans un autre processus après retrait du plan ou même de toute la capture historique fictive, bloqué un lancement concurrent et refusé une remise qui revenait après un aller-retour STOP → RESUME. La correction distingue les deux dossiers fictifs de sept pièces (7 contre 8 références), refuse de rattacher le même identifiant à un autre plan et ne relit pas un résultat corrompu.

Les sept pièces réelles ont été lues une fois par la chaîne manuelle hors ligne sur une capture temporaire et strictement bornée (voir le [reçu expurgé](evidence/l06-manual-real-report.redacted.json)) ; ni la remise persistante ni les cartes M04 ni la file native n'ont été lancées sur ce corpus. Cette recette de redémarrage utilise des dossiers fictifs. Le [témoin de passage dans le planificateur DEV](DELIVERY-QUEUE-WITNESS.md) est également fictif. Pas de déploiement, accès iPhone ou exécution de modèle.
