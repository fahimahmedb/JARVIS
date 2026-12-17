# M06 — restauration d’une copie D04 antérieure aux deux marqueurs

17 décembre 2026 · **Comparateur DEV à périmètre borné. Aucun état restauré n’autorise une reprise.** Le cas nouveau n’est pas l’omission partielle déjà couverte par M03 : la copie entière est cohérente, mais elle précède la liaison et ne contient **aucune des deux traces locales**.

[Témoin exact](d04-restore-witness.py) · [Terminal des 18 cas](d04-restore-terminal.log) · [Quatre réouvertures](d04-restore-reopen.json) · [Sources](d04-restore-sources.json) · [Empreintes](D04_RESTORE_SHA256SUMS).

## Résultat qui change la décision

| Copie examinée | Référence fournie séparément dans la fixture | Verdict |
| --- | --- | --- |
| Ancienne copie, intègre, zéro marqueur | État plus récent + preuve D04 exacte | Historique différent et liaison attestée absente de la copie : **BLOCK, aucun rejeu**. |
| Même copie | État plus récent, mais preuve attendue absente | Écart connu et preuve manquante : **BLOCK**, pas d’inférence « aucun effet ». |
| Même copie | Aucun ancrage indépendant de la fraîcheur | **BLOCK**, même si la copie se lit. |
| Copie récente, deux marques intactes | État récent concordant | Le bail à réconcilier demeure **BLOCK**. Ce n’est ni un bail actif réutilisable ni un droit de reprise. |
| Copie au bon état, historique borné identique, sans bail | Référence distincte correspondante | Comparaison seule. Aucune reprise, autorité ou promotion accordée. |

Le témoin lit le statut, le motif, la génération, le reçu, la provenance et les événements de la tâche sélectionnée. Il distingue le STOP global du STOP du projet. Un STOP ultérieur, même suivi d’une reprise laissant le même bit final, n’est pas effacé de l’historique ; une modification du seul autre projet ne change pas cette comparaison. Un résultat racine local identique n’est jamais une clôture D04 reconnue.

## Pourquoi il faut un raccord

- [M03 `9a801ee`](https://github.com/fahimahmedb/JARVIS/blob/9a801ee4256701f521ef79b9a8762d2a653f6c40/evidence/dot/m03-partial-snapshot-20261217/RECEIPT.md#L5-L25) couvre la perte d’**une seule** trace sur un Store synthétique. Le témoin ci-joint reconstruit le postimage Core exact `22ae4d8beb417c20e33fdd6d02c106dd428d9ab5` et réemploie sa définition SQLite ainsi que ses marqueurs, **sans importer ni démarrer le Store**. On injecte uniquement des lignes fictives dans deux connexions SQLite en mémoire.
- Le [R4 historique](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/evidence/m06/F24_POST_SNAPSHOT_EFFECT_DEV_20261213.md) avait établi le principe sur le schéma historique Hermes. Exécuté ici sans changement de son SQL, avec un lecteur mémoire à la place du lecteur de fichiers, son comparateur retourne `BLOCK / no such column: title` sur ce nouveau schéma. Ce refus est un constat d’incompatibilité de schéma, pas une preuve de comparaison D04 réussie. Aucun ancien test R4 n’est rejoué.
- Le [rapprochement M03–M04–M06](https://github.com/fahimahmedb/JARVIS/blob/181dfdf07a4f0e8bba33bebada32b76f55e68c86/evidence/dot/m06-assurance-continuation-20261217/CROSS_READBACK.md) fournit le contexte et les empreintes exactes ; un reçu de texte archivé n’est pas un reçu d’exécution. Ce lot est antérieur à la validation du nouveau profil de compatibilité et ne couvre pas ce profil.

## Reproductibilité et limites

CPython 3.13.5, SQLite 3.46.1 ; neuf blobs rehashés avant et après. Les dix-huit cas du témoin ont réussi, y compris les refus attendus. Les SHA-256 des **octets SQLite** de génération sont `9ef108da25371bbfedf9a56dc10e7d8810d93650de43957af051ffb85591fe1a` (copie ancienne) et `fcbb983743f5ab3779107dccd5e9fbe394c2ed64e42396a00ef98e7c7abf349a` (copie plus récente), distincts des empreintes de l’historique logique. Quatre nouvelles invocations Python, alimentées par des octets sérialisés puis reconstruits en mémoire, retrouvent les mêmes verdicts ; elles ne reprennent aucune connexion ni objet du producteur. Les numéros de processus locaux peuvent être identiques entre environnements isolés et ne prouvent pas cette séparation.

Reproduction hors ligne : composer un JSON `{nom: texte UTF-8 exact}` à partir de [sources.json](d04-restore-sources.json), sans reformater les fichiers d’origine. Exécuter `python3 -I -S -B d04-restore-witness.py < sources-packet.json`. Le mode `--emit-fixtures` produit le jeu de copies et références synthétiques ; le mode `--reopen` lit un paquet `{sources,snapshot,separate_reference,separate_citation}`, contenant respectivement les sources textuelles, la copie compressée base64, l’ancrage attendu fourni séparément et la preuve exacte encodée en base64. Pour les quatre contrôles, choisir les variantes du tableau. La séparation constatée ici est logique et entre invocations, **pas** un stockage physique indépendant, une attestation d’autorité ou un RPO/RTO qualifié.

**Critère de la suite :** obtenir, du mécanisme de production déjà admis, une observation actuelle et indépendante de la lignée, ainsi que l’autorité effective et la réconciliation des effets postérieurs ; tant qu’une pièce manque, conserver la quarantaine et le STOP le plus restrictif, sans toucher aux autres projets. Ce témoin n’est ni un nouveau registre, ni un déclencheur, ni une reprise réelle. Aucun changement de code d’exécution, runtime, permission ou accès ; R09 en PARK et C2 en STOP.
