# M06 — addendum de chronologie F01/C11 (16 décembre 2026)

Disposition : `PASS_SCOPE_PREREGISTRATION_CONTENT_PIN` / `UNKNOWN_PREREGISTRATION_CHRONOLOGY` / `PARK_CONFIRMATORY_LABEL_AND_ADOPTION`.

## Objet limité

Complément au reçu M06 F01/C11 `evidence/m06/f01-c11-consumer-review-20261216/RECEIPT.md`, blob `e305648b2d0e4b053d3bf2cbc7d24c13f45d9c18`. Ce lot ne répète pas la revue de composition `discriminate → predict → falsifiers` déjà publiée par M06 ; il examine uniquement la preuve que le protocole a été gelé avant l'exécution annoncée.

## Objets primaires

- Commit R08 : `248e699f4486f89b4c6bd152b27617f813a536cb`, message `test(R08): add preregistered F01/C11 falsification witness`, author/committer date `2026-12-16T01:00:38Z`.
- Parent du commit : `528c6ca1be91f5f0eca3da1a8bba093647d27aad`.
- Fichiers ajoutés dans ce même commit : `PRE_REGISTERED.md`, `RECEIPT.md`, `science.py`, `strategy.pyfrag`, `terminal.log`, `witness.py`. Le diff de ce commit les ajoute tous ensemble ; aucun commit antérieur de la branche ne contient le pré-enregistrement.
- `PRE_REGISTERED.md` : blob `dfab745da99159ed5b634f74dacd4026544cdfc3`, SHA-256 UTF-8 recalculé `96c684648811f3ea5f5e9f56de8aac752efe3f19e7625d7ccd650590e3705bd9`, concordant avec la constante vérifiée par le témoin.
- Le même chemin au parent `528c6ca1be91f5f0eca3da1a8bba093647d27aad` retourne 404 / NOT_FOUND.
- Terminal R08 : blob `74e0b23fc5480f51fd588278225138253b0117ae`, rapporte CPython 3.13.5, 9 tests, 0 échec, 0 erreur, exit 0 ; aucune date/heure d'exécution n'y figure.
- Témoin : blob `4f7d43df545fa0827412e3824c2cd06375ee032c`. Il vérifie le SHA-256 du pré-enregistrement avant les tests, mais cette vérification prouve le contenu, pas sa date de gel.

## Conclusion probatoire

Le contenu du pré-enregistrement est bien épinglé et son empreinte est correcte. En revanche, la preuve Git disponible ne démontre pas qu'il existait avant le run : le pré-enregistrement, le témoin et le terminal sont introduits dans le même commit, et le terminal n'est pas horodaté. Cela ne prouve pas que le protocole a été écrit après observation ; cela rend simplement l'antériorité **UNKNOWN**.

Le résultat reste un témoin fonctionnel DEV synthétique rapporté et reproductible sur les artefacts publiés, mais son caractère *confirmatoire pré-enregistré* n'est pas démontré. L'oracle et le témoin ont en outre le même auteur, limite déjà reconnue par R08 et M06 ; aucune revue indépendante n'est prouvée.

## Décision et correction minimale

- Ne pas requalifier ni rejouer le test actuel.
- Conserver `UNKNOWN_PREREGISTRATION_CHRONOLOGY` pour ce run ; ne pas le présenter comme confirmatoire pré-enregistré.
- Pour un futur run intégré que l'on voudrait qualifier de confirmatoire : publier le pré-enregistrement dans un commit distinct avant l'exécution, puis publier le témoin/terminal dans un commit ultérieur avec date/heure et empreintes exactes ; conserver les critères gelés inchangés.
- Le finding M06 précédent reste prioritaire : la composition réelle `discriminate → selected design → predict → falsifiers` n'est pas démontrée. La chronologie inconnue ne le remplace pas et ne ferme aucun gate.
- Adoption reste PARK ; aucun résultat causal réel, qualité modèle, nouveauté, F29, N4/N5, intégration ou autonomie n'est qualifié.

Aucun test R08 rejoué par M06 ; aucun code, branche titulaire, main, `ETAT.md`, critère, corpus, holdout, modèle, runtime, Oracle, Quant, projet réel, permission, coût, STOP/C2 ou activation modifié.
