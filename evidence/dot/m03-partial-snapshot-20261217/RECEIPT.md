# M03 · Défense du bail D04 si une copie perd une trace

17 décembre 2026 · **DEV synthétique : 6/6 contre 1/6 avant le diff.** Correctif proposé, non intégré.

La [barrière précédente](https://github.com/fahimahmedb/JARVIS/blob/9711cb5231d4299b879235555a1df4853d6ce921/evidence/dot/m03-bundle-fence-20261217/RECEIPT.md) bloquait la clôture sans citation et la réattribution à l’expiration **tant que l’événement D04 était présent**. Ici une copie SQLite réelle du témoin a été produite et rouverte. Une seule trace a été omise dans cette copie, jamais dans l’original. Le Store a alors pu créditer un résultat local ou réattribuer un bail dans le témoin de référence : le problème était bien le manque de preuve, pas l’intégrité physique de SQLite.

**Diff défensif.** Le [prototype](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/RECEIPT.md) inscrit maintenant, dans la même transaction, une marque sur la ligne de tâche et l’événement lié au bail. Un seul marqueur conservé suffit à **bloquer** la clôture ordinaire ou le rejeu ; objecter séparément que la preuve de remise est complète exige **les deux**, concordants, sur le bail actif. Une interruption avant commit supprime les deux marques. La projection de quarantaine reste limitée au périmètre et aux raisons prévus.

| Contrôle | Résultat exact après correction |
|---|---|
| Copie sans l’événement, ligne présente, réponse racine valide | `BLOCK / DOCUMENT_BUNDLE_CITATION_REQUIRED`, aucun reçu. |
| Copie sans l’événement, bail expiré | `BLOCK / DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN`, une seule acquisition enregistrée, aucun rejeu. |
| Même omission, ligne déjà redevenue `PENDING` | Pas de nouvelle acquisition ; quarantainée avant sélection. |
| Événement valide mais marque de ligne absente | Aucune remise au contrôleur. |
| Liaison intacte | Une seule marque de ligne et un seul événement, aucun crédit de mission. |
| Écriture interrompue | Transaction annulée : ni marque résiduelle ni événement orphelin. |

[RED](RED.log) : cinq échecs ciblés sur six, zéro erreur, 0,653 s. [GREEN](GREEN.log) : six sur six, ni erreur ni test sauté, 0,585 s. Aucune répétition des lots précédents, aucun effet externe ni nouvelle action réelle.

## Ce que cela ne protège pas

- Une **copie complète antérieure à la liaison** ne porte **aucun des deux** marqueurs. Son intégrité seule ne peut autoriser une reprise. La [preuve M06 R4](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/evidence/m06/F24_POST_SNAPSHOT_EFFECT_DEV_20261213.md#L5-L10) avait déjà exercé un effet synthétique survenu après sauvegarde. Réutilisée sans rejeu : une lignée ou une preuve d’effet absente/inconnue impose `BLOCK / NO_REPLAY`. Cette proposition n’ajoute pas de registre externe ni de preuve de conservation distante.
- La proposition est limitée à la **liaison déjà prise**. Elle ne transforme pas une intention avant acquisition en reçu ni n’empêche un ancien moteur qui ignorerait le prototype d’admettre sa tâche racine. Il faut une seule route admise et authentifiée avant toute installation.
- La nouvelle valeur du motif sur une ligne `LEASED` indique « trace de liaison à réconcilier », pas un résultat terminal. Les futurs consommateurs doivent distinguer statut, motif et preuve. [Le raccord M04 vérifié](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/RECEIPT.md) utilisait les anciens blobs et n’est pas transféré à ce delta.
- L’authentification de l’autorité, la clôture positive après citation M06, la reprise réelle, le contrôle du quota de recherches avant claim et l’évaluation de la concurrence/performance restent séparés. C2 STOP / T03 NON_EXECUTED / T04 BLOCK / N4 et N5 BLOCK inchangés.

## Reproduire sur la copie jetable

[Diff](proposal.patch), [témoin exact](test_document_partial_snapshot.py.txt), [empreintes](SHA256SUMS). Python 3.12.16, SQLite 3.55.0 sérialisé, Git 2.56.1, DEV cloud local uniquement, isolation de l’environnement Git et refus des sockets via le pilote. Pas de service, modèle, réseau, projet réel ni installation. Chaque phase vérifie dix blobs avant et après. Les dossiers de test sont supprimés sans résidu. Seuls cinq chemins privés ont été masqués dans les traces RED ; SHA‑256 brut `cbe75df3a47617032f82feff06961a58148f96a977a908ad2ae6790addb11e3a`.

1. Vérifier `sha256sum -c SHA256SUMS`. Reconstituer les neuf fichiers de [pins.json](pins.json) sous `base/`, en prenant la [capsule précédente](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source), puis en appliquant les trois propositions **uniquement dans cette copie**, dans l’ordre : [reprise ciblée](https://github.com/fahimahmedb/JARVIS/blob/b3b07a9e1bde0644f757bebd2bb97a83f095bc26/evidence/dot/m03-admit-next-20261217/supervisor.patch), [liaison documentaire](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/proposal.patch), [barrière d’expiration](https://github.com/fahimahmedb/JARVIS/blob/9711cb5231d4299b879235555a1df4853d6ce921/evidence/dot/m03-bundle-fence-20261217/proposal.patch). Copier les deux témoins publiés comme helpers sous `base/tests/test_document_bundle_fixture.py` et `base/tests/test_document_bundle_closure.py`. Le pilote ne relance pas leurs suites.
2. Copier `run.py.txt` sous `run.py` et `test_document_partial_snapshot.py.txt` sous `test_document_partial_snapshot.py`. Archiver les journaux fournis.
3. Exécuter `python3 -I -S -B run.py`. L’essai initial part des blobs épinglés ; le second applique ce seul diff et rehash [ses postimages](postimages.json). Les sorties produites sont locales, et ne justifient aucune manipulation sur un stockage réel.

**Décision :** conserver la proposition comme preuve défensive sur la disparition de **l’une** des deux traces. Sans preuve indépendante d’une lignée complète, ne pas rejouer le travail restauré. Aucune modification du produit, ni déploiement, ni changement de règles d’arrêt.
