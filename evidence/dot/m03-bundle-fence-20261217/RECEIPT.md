# M03 · Empêcher la clôture ou le rejeu d’un D04 déjà lié

17 décembre 2026 · **Correctif proposé, qualification locale synthétique uniquement : 20/20.** Pas de fusion, de déploiement ni d’autorité supplémentaire.

Dans le [lot précédent](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/RECEIPT.md), le nominal ne pouvait pas donner de reçu parce que le témoin lui-même s’arrêtait avant `finish`. Le nouveau lot vérifie le **comportement du Store** si un appelant lui présente quand même le bon résultat de la tâche racine, ou récupère le bail après expiration. La documentation précédente ne prouvait ni l’un ni l’autre.

## Preuves nouvelles

| Situation | Avant le patch | Avec la proposition |
|---|---|---|
| Réponse locale exacte, aucune citation | Un `DONE_VERIFIED` est attribué au calcul de la fixture. | `BLOCK / DOCUMENT_BUNDLE_CITATION_REQUIRED`, zéro reçu, sans même refaire le calcul de la fixture. |
| Bail lié arrivé à expiration | Le candidat historique réattribue la même tâche, génération 2, deuxième tentative. | Quarantaine `BLOCK / DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN`, génération 2 comme clôture du précédent bail, **une seule tentative**. Le blocage reste observable après réouverture ; pas de nouveau travail sur cette tâche. |
| Ancien enregistrement durable déjà revenu en `PENDING` | La file le sélectionne. | La file détecte la liaison et le met en quarantaine avant sélection. |
| Travailleur initial qui rend son résultat pendant la récupération | Refus de bail périmé ; aucun motif de quarantaine fiable communiqué. | Retour du blocage déjà durable du **même** bail, aucune réussite locale créditée. |
| Liaison d’identité dont les métadonnées sont invalides | Le bon résultat local peut quand même être crédité. | L’événement n’est jamais pris pour une approbation ; le Store refuse de clôturer. |
| Autre projet et tâches sans liaison | L’ancien parcours fonctionne. | Un autre projet achève son travail sans toucher au bail du projet bloqué ; une tâche sans liaison conserve ses reprises bornées et son reçu local ordinaire. STOP et reprise gardent leur motif propre. |

[Avant : 5 échecs ciblés sur 8, sans erreur](RED.log). [Après : 20/20](GREEN.log), soit les 8 cas nouveaux et 12 méthodes Core existantes de la [capsule](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/tests/test_core.py). Aucun test sauté ou erreur. Les 17 tests de liaison et 39 tests de continuation précédents ne sont pas rejoués ni comptés ici.

## Portée de la proposition

[Diff](proposal.patch) : Core +34/−3, Supervisor +2/−1. Seule la présence de l’événement synthétique `D04_FIXTURE_BUNDLE_BOUND` déclenche ce refus. Le lien inscrit en base ne vaut ni citation acceptée ni conséquence externe. Le traitement de l’expiration et de la sélection reste dans la transaction existante ; il révoque le titulaire et affiche l’incertitude sans la résoudre. Les deux motifs remontent dans le cycle **documentaire** qui a été corrigé au [premier lot](https://github.com/fahimahmedb/JARVIS/blob/b3b07a9e1bde0644f757bebd2bb97a83f095bc26/evidence/dot/m03-admit-next-20261217/RECEIPT.md). Aucun nouveau registre, service, changement de permission ou schéma.

Ce patch ne définit volontairement **aucun chemin positif de clôture D04** : création, authentification, persistance et décision de revue citation restent des prérequis. Une politique de comparaison des preuves et de reprise autorisée contre un éventuel effet externe n’est pas mise en œuvre. Un marqueur durable manquant ou une restauration antérieure au marqueur restent hors de ce périmètre. Mesurer le coût de la requête sur un volume représentatif avant une éventuelle intégration ; cette preuve ne qualifie ni concurrence native, ni performances, ni transport. Ne pas élargir ce refus aux autres types de tâches sans preuve et autorisation distinctes.

## Reproduire sur la copie jetable

Python 3.12.16, SQLite 3.55.0 sérialisé, Git 2.56.1, DEV cloud hors ligne, aucune installation. Dépôts et SQLite exclusivement synthétiques. Le premier transfert des fichiers vers le dossier temporaire a échoué avant exécution sur la taille de l’argument ; les fichiers ont ensuite été matérialisés en deux lots et rehashés. Pas de résultat de test attribué au premier appel.

1. Copier ce dossier de preuves ; vérifier `sha256sum -c SHA256SUMS`. Sous `base/`, placer les fichiers de la [capsule](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source) mentionnés dans [pins.json](pins.json) sauf les deux nouveaux fichiers de la liaison D04. Ne pas prendre ceux de `main`.
2. Dans `base/` uniquement, appliquer le diff de reprise de [b3b07a9](https://github.com/fahimahmedb/JARVIS/blob/b3b07a9e1bde0644f757bebd2bb97a83f095bc26/evidence/dot/m03-admit-next-20261217/supervisor.patch), puis la [proposition D04](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/proposal.patch) et placer son [test exact](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/test_document_bundle_fixture.py.txt) sous `base/tests/test_document_bundle_fixture.py`. Le pilote compare les neuf blobs existants plus le nouveau test avant de lancer les deux essais ; [postimages](postimages.json) vérifiées après. Le premier essai utilise le sujet assemblé ; le second applique seulement le diff de cette page, en copie temporaire.
3. Copier les deux fichiers texte sous les noms `run.py` et `test_document_bundle_closure.py`. Archiver les sorties fournies avant d’exécuter `python3 -I -S -B run.py` : le pilote crée des sorties neuves et vérifie exactement la liste des échecs attendus. Aucun test Maintained avec lancement de processus externe n’est inclus.

L’[intégrité](SHA256SUMS) couvre les pièces publiées. Cinq occurrences du répertoire temporaire sont masquées dans la trace RED, la seule modification aux sorties enfants. SHA‑256 brut du témoin rouge : `e9171797f8b32cd0135d46531675b7fafda90a1cbd57e75d7758b59ff0ebfd17`. Durées des enfants : 0,931 s et 1,682 s ; aucun résidu de fixture. Lire « 20/20 » comme la qualification de ce seul assemblage, pas comme une suite produit complète.

**Suite :** rattacher la vérification des preuves du M04 et des citations du M06 au même vecteur D04-v1 avant d’étudier une clôture positive. En cas d’identité ou d’effet inconnu, garder la ligne bloquée et reprendre un autre travail utile ; aucune dérogation STOP. C2 STOP / T03 NON_EXECUTED / T04 BLOCK / N4 et N5 BLOCK inchangés.
