# M03 · Rattacher trois sources D04-v1 à un seul bail

17 décembre 2026 · **Proposition vérifiée en DEV synthétique : 17/17. Non intégrée, non activée.**

Le producteur sélectionné ne remet que le document de la tâche racine. Le nouveau témoin garde les trois chemins demandés par D04-v1 dans un périmètre figé avant acquisition. Il attache cette identité à **un bail déjà détenu** et conserve une trace d’identité dans SQLite. Le navigateur, le registre natif et la file réelle ne sont pas utilisés. Pas de crédit de mission : le nominal s’arrête avant lecture et finalisation.

## Ce qui a été exécuté

| Cas | Observation |
|---|---|
| [Défaut initial](RED.log) | Le [producteur historique](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py#L76-L104) renvoie seulement `brief.txt` au lieu de trois chemins, bien que le bail local soit valide. Un échec attendu, aucun défaut d’exécution du test, 0,091 s. |
| [Prototype définitif](GREEN.log) | 17 cas nouveaux, 0 échec, 0 erreur, 0 omission, 1,819 s. La première révision avait 16 cas ; le résultat final n’additionne pas les deux révisions. |
| Nominal, sans dérogation | Préparation `PENDING` sans mutation → une acquisition par le vrai `Store.run_once` de la capsule → un événement `D04_FIXTURE_BUNDLE_BOUND` sur ce propriétaire et cette génération → `BLOCK` car le témoin n’a pas de validation de citation. Ordre `SUBMITTED → LEASED → D04_FIXTURE_BUNDLE_BOUND → BLOCK`. Zéro appel à l’observateur, recherche, renouvellement ou `finish` dans ce parcours. Zéro reçu. |
| Réouverture et doublon | Même événement et même ligne bloquée après fermeture/réouverture SQLite ; pas de bail supplémentaire sur cette ligne. Deux préparations d’un même bail ne peuvent pas écrire deux liaisons. Une liaison réussie ne peut pas émettre deux fois la paire destinée au contrôleur. |
| Révocation et réconciliation | Version changée avant l’acquisition ou pendant l’écriture, HEAD différent avec octets inchangés, autre projet/propriétaire, génération de remplacement, STOP puis reprise, liaison corrompue et erreur avant commit : aucune seconde liaison ni aucun reçu de mission. Quand l’identité a déjà été écrite, elle est conservée comme preuve d’identité, non comme preuve d’effet. |
| Couverture/path | Dans un cas séparé, les pages des trois documents sont relues à partir des objets Git locaux synthétiques. `docs/a.txt` et `evidence/b.txt` partagent le même blob et restent distincts : l’échange de leurs pages est refusé. Les requêtes initiales sont conservées et les zéros attendus sont explicites. Le test ne lance pas l’adaptateur M04 natif. |

[Proposition de module](proposal.patch) et [tests exacts](test_document_bundle_fixture.py.txt). Les trois chemins doivent être déclarés dans l’enveloppe **avant** le seul claim. Le module vérifie le manifeste documentaire, l’origine Git distincte du document racine, les chemins/blobs/SHA‑256 et la version fournie par le contrôleur. Il emprunte le même `LeaseScope`, ne modifie ni le manifeste historique ni `Store.submit`. Il enregistre un seul événement d’identité avec la transaction d’événements existante et revalide l’autorisation après commit avant tout retour au contrôleur. Aucun nouveau schéma ni mécanisme de reprise automatique.

Cette première proposition ne traite que les tâches `PENDING` n’ayant jamais eu de tentative. Une génération de remplacement est refusée : un nouveau bail ne résout pas un effet éventuellement produit par l’ancien. Cette limite est volontaire, ne désactive pas la politique d’expiration historique et ne confère aucun droit de lire ou d’agir en production.

## Vecteur à consommer séparément

[Vecteur M03](fixture_vector.json), extrait à l’identique du JSON dans [GREEN.log](GREEN.log) et recontrôlé. Les trois chemins, blobs, SHA‑256 et recherches correspondent au [vecteur D04-v1 de M04](https://github.com/fahimahmedb/JARVIS/blob/1ec00377396180782e5871f97a9a45653ecaed1d/evidence/dot/m04-d04-v1-20261217/d04.py#L58-L94), **pas** son autorité, sa tâche, son HEAD ni sa génération. Le commit local `98c75a6fc237ce70d589f29ca2c8e6904d03697b` n’est pas un commit GitHub. Les anciennes preuves M04/M05/M06 ne peuvent pas être reportées sur ce bail. Voir le [contrôle de non-transfert M04](https://github.com/fahimahmedb/JARVIS/blob/8f8d59c456c13cc0cd26163313c7a5f95c8e65c2/evidence/dot/m04-provenance-20261217/RECEIPT.md).

- Enveloppe SHA‑256 `b179079f5ca31099916fe471b2aecbcbe93670461d8bd840b0fb435d356d68ff`.
- Liaison SHA‑256 `fc683269fad550af86926cef2e3f63e074e87a75eb7500cc91a9f8937352cc78` pour `supervisor-worker`, génération 1.
- Manifeste du jeu de documents `d95283d7a60bad52b8a7a3b3a9fb3a98c60e9222` ; manifeste Git de la tâche racine `a4c7a8d3c0f86165f81d58e6d2338fd79ff08caa`. Ce sont deux objets différents.

## Reproduction et intégrité

Python 3.12.16, SQLite 3.55.0 sérialisé, Git 2.56.1, DEV cloud isolé. Audit Python interdisant les ouvertures de sockets, Git limité aux dépôts locaux synthétiques et protocoles interdits, pas d’installation. Il ne s’agit pas d’une qualification de l’isolation native. Les [six fichiers de base](pins.json) de la [capsule sélectionnée](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source) ont été rehashés avant et après. Sept fichiers contrôlés pour la comparaison historique, huit pour le nouveau test, [postimages](postimages.json) incluses. Le pilote a vérifié la forme de l’échec historique, les 17 réussites, le code de sortie et le nettoyage des dossiers. Trace RED publiée : un seul chemin privé dans la pile remplacé par `<SYNTHETIC>` ; SHA‑256 brut `2cc2cdaee72d7326ab48e51f4ad04101afdc9c34064995aded52564cce981505`. Les autres sorties de test ne sont pas réécrites.

1. Copier ce dossier de preuves en local, vérifier `sha256sum -c SHA256SUMS`, puis placer sous `base/` les six fichiers nommés dans [pins.json](pins.json), en gardant les chemins de la capsule, pas ceux de `main`.
2. Dans la copie jetable, copier `run.py.txt` vers `run.py` et `test_document_bundle_fixture.py.txt` vers `test_document_bundle_fixture.py`. Archiver les sorties fournies avant le nouveau lancement.
3. Exécuter `python3 -I -S -B run.py`. La comparaison historique n’applique rien ; le nouveau témoin applique seulement [le patch](proposal.patch) à une autre copie temporaire. Pas d’accès réseau, pas de test sur un vrai projet. Le contrôle 39/39 du [lot précédent](https://github.com/fahimahmedb/JARVIS/blob/b3b07a9e1bde0644f757bebd2bb97a83f095bc26/evidence/dot/m03-admit-next-20261217/RECEIPT.md) n’a pas été rejoué ni transféré à ce module.

## Ce qui reste bloqué

La source de la requête et la version sont fournies par une fixture de confiance en mémoire, **pas** authentifiées. Le module ajoute un événement d’identité à SQLite, pas une archive probante de la requête ou des citations. La vérification avant remise ne rend pas atomiques Git, l’autorité et un futur effet distant ; le garde composite doit être revérifié au point d’effet et avant crédit par le contrôleur. La paire brute de M04 reste un bail actif et ne suffit pas à vérifier l’objectif. Le verrou de remise unique ne peut pas contrôler ce qu’un appelant ferait d’une paire déjà reçue.

**Prochain test distinct :** faire consommer à M04/M06 ce vecteur exact, avec preuve de chaque requête originale et contrôles cités avant toute validation, sans réutiliser les anciens reçus. Puis seulement tester l’admission authentifiée réelle, le consommateur épinglé, la persistance du verdict et les garde-fous sur le cycle sélectionné. Ne pas brancher ce prototype au chemin par défaut, ne pas promouvoir ni réarmer une tâche bloquée. C2 STOP / T03 NON_EXECUTED / T04 BLOCK / N4 et N5 BLOCK inchangés.
