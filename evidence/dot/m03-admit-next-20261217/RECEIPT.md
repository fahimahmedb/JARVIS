# M03 · Reprise du cycle documentaire après un refus

17 décembre 2026 · **Correctif proposé, éprouvé uniquement sur la capsule synthétique. Non intégré, non activé.**

**Résultat.** Avant : cinq échecs ciblés sur neuf nouveaux tests. Après : **39/39**, dont les neuf nouveaux tests et les trente méthodes existantes de `test_supervisor.py`. Pas d’erreur ni de test ignoré. Le correctif fait réapparaître les tâches bloquées au cycle suivant sans les relancer. Il n’autorise pas à reprendre un effet inconnu.

## Cas réel du candidat de développement

Après une admission, un commit modifie un autre fichier sans changer la source ni son manifeste. Le [contrôle de provenance](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py#L76-L104) refuse correctement l’ancien objectif. [Le Store](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/core.py#L466-L513) inscrit alors `BLOCK / DOCUMENT_SCOPE_PRE_EFFECT_REFUSED` avant tout appel à l’observateur. Au réveil suivant, [l’admission](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py#L106-L143) pouvait dire `IDLE_NO_ADMISSIBLE_WORK` sans signaler la ligne en attente de rapprochement. L’exécution était bien inactive ; l’erreur portait sur le compte rendu d’admission. Le [témoin antérieur](https://github.com/fahimahmedb/JARVIS/blob/1b2ef91cb7b4bc805987bad545d92e633b48a6a6/evidence/m03/stale-origin-continuation-relay1443/RECEIPT.md#L7-L11) concernait d’autres blobs. Le nouveau test établit le défaut sur la capsule sélectionnée.

[Diff proposé](supervisor.patch) : uniquement `Supervisor.admit_next`, +15/−1. Le cycle documentaire projette les lignes `BLOCK` portant les motifs durables `DOCUMENT_SCOPE_PRE_EFFECT_REFUSED` et `STOP_EFFECT_OUTCOME_UNKNOWN`, dans le projet et la capacité concernés. Un conflit d’admission déjà détecté reste prioritaire dans cet affichage, sans doublon ; le motif durable en base reste intact. Aucun diagnostic plus précis n’est inventé à partir d’un refus générique. STOP global et projets arrêtés conservent leur priorité. Ni base, ni événement, ni reçu, ni autorisation modifiés par cette projection.

- **Sans autre tâche :** admission `BLOCK` et motif visible ; exécution `IDLE_NO_ADMISSIBLE_WORK`. Réouverture de la même base et deux nouveaux passages sans nouvelle prise de bail sur la tâche, sans effet, sans reçu et sans changement d’état.
- **Autre projet, travail neuf ou déjà prêt :** le blocage reste affiché. Une seule acquisition, le même bail jusqu’à la finalisation et un seul reçu pour le projet indépendant. L’ancien enregistrement reste inchangé.
- **STOP puis reprise :** l’effet incertain reste en quarantaine ; pas de nouvelle observation ni de reçu. Le test ne reconstitue pas un effet externe. Les restrictions hors catalogue, capacité et le cycle par défaut sont maintenus.

## Identité et exécution

Point de départ : [capsule source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source) au commit `072b166c1936a3065cd025dfa57a66f8c18a09a9`, **pas les fichiers produit de main**. Six [empreintes Git](pins.json) recalculées avant/après ; Core `b9b480dbcf5847aefcf73803223a67473f65b57d`, Supervisor avant `4be0ec9cee0976e6d5ea779a7c73b6a48155864f`, après `dddb0c240a92589a97fef5c3ee83c691b5852986`. Le nouveau test a le blob `3432e34881b9819d14f6cb4e173f2e792a91559b`. [Diff applicable à cette capsule seulement](supervisor.patch), vérifié avec `git apply --check` puis appliqué dans la copie temporaire de test.

| Étape | Sélection | Résultat enfant |
|---|---|---|
| [Avant](RED.log) | 9 nouveaux tests, témoin inchangé | 5 échecs de restitution attendus, 4 contrôles réussis, 0 erreur, 1,175 s, code 1 |
| [Après](GREEN.log) | 9 nouveaux + 30 existants dont 14 de cycle documentaire | 39 réussis, aucun échec, aucune erreur ni omission, 3,389 s, code 0 |

Python 3.12.16, SQLite 3.55.0 (`threadsafety=3`), Git 2.56.1. Le [pilote exact](run.py.txt) vérifie la liste des cinq échecs, les comptes et les empreintes ; sortie globale 0. Deux dossiers temporaires de tests supprimés, aucune fixture résiduelle. Les sept occurrences du répertoire temporaire dans les traces d’échec publiées sont remplacées par `<SYNTHETIC>` ; aucun autre changement de journal. L’empreinte SHA‑256 de la sortie rouge brute locale, avant masquage, vaut `89387d44394e6fdb2f7cd5e8bba3236784700db85297be7036b03a6c87c8dbdc`. [Intégrité des fichiers publiés](SHA256SUMS).

### Reproduction dans une copie DEV isolée

1. Copier ce dossier de preuves seul dans un répertoire vierge. Vérifier `sha256sum -c SHA256SUMS`. Dans un sous-dossier `base/`, déposer uniquement les six fichiers nommés dans `pins.json`, en gardant leurs chemins depuis la [capsule](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source). Le pilote vérifie leurs empreintes. Ne pas prendre le répertoire `jarvis/` de main.
2. Copier `run.py.txt` sous le nom `run.py` et [le nouveau test](test_document_continuation.py.txt) sous `test_document_continuation.py`. Les suffixes texte évitent leur découverte automatique dans le dépôt. Archiver les journaux fournis avant le lancement : le pilote crée ses propres `RED.log` et `GREEN.log`.
3. Dans cette seule copie, avec Python standard, Git local et SQLite sérialisé : `python3 -I -S -B run.py`. Aucun service, téléchargement, compte, modèle ni installation. Comparer les tests et les empreintes, non les durées ni les chemins temporaires. Ne pas republier ces chemins.

## Limites de décision

L’essai passe par [Supervisor.cycle(document_observer=…)](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py#L195-L235), des dépôts Git locaux synthétiques, SQLite et la lecture documentaire synthétique. Il ne prouve ni transport natif, ni service, ni consommation réelle par M04, ni citation persistée. Ce n’est ni la suite du dépôt complet, ni une répétition de la composition R07. Les huit contrôles supplémentaires de `test_supervisor_baseline.py` ne sont pas inclus. Le [périmètre PR106/PR99](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/INTEGRATION_BOUNDARY.md#L11-L17) demeure : quarantaine STOP déjà présente dans cette capsule, escalade PR99 absente. La récupération après **expiration d’un bail et effet externe incertain** n’est pas résolue par ce diff. Pas de modification de main, des branches de travail, du code produit ni des règles d’arrêt. C2 STOP / T03 NON_EXECUTED / T04 BLOCK / N4 et N5 BLOCK inchangés.

**Contre-lecture.** M06 a rapproché les six blobs, reconstruit en mémoire la postimage et contrôlé les empreintes des deux journaux, sans rejouer les essais. Cette relecture ne qualifie pas le futur assemblage produit. Les blocages rapportés se limitent au périmètre sélectionné, pas à l’ensemble du système.

**Remise.** Avant toute adoption : revue distincte du delta sur le candidat réconcilié, puis tests du périmètre retenu. [Contrat de remise M03 → M04](HANDOFF.md) proposé séparément, non activé. Aucune reprise automatique de la ligne bloquée. Retour arrière sur la copie jetable uniquement : abandonner la postimage et repartir des six empreintes ; ne jamais débloquer de ligne ni réarmer STOP pour revenir en arrière.
