# R08 / M04 | Compter les constats sans confondre chemins et preuves indépendantes

**17 décembre 2026 · DEV synthétique exécuté et archivé.** [Calcul](r08-literal-support.py) · [Résultat](r08-literal-support.json) · [Terminal](r08-literal-support-terminal.log)

Deux chemins de la fixture D04 ont des octets identiques. Ils comptent bien pour **deux lectures autorisées et deux reçus par chemin**, mais pas pour deux contenus distincts, et pas pour deux observations scientifiquement indépendantes. Cette proposition ne change ni le budget de lecture ni l'admission. Elle sert à répondre à une question strictement littérale sur le **corpus synthétique épinglé**, sans faire un appel supplémentaire.

## Expérience discriminante

R08 prend la [remise M04 profilée](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json), le [vecteur d'origine](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/undefinedfixture_vector.json) et les trois flux exacts. L'égalité d'octets est définie par le couple blob+SHA‑256 déjà corroboré dans la fixture. Deux chemins de même contenu ont nécessairement le même état pour une même recherche littérale et le même mode en lignes. Les demandes effectivement émises restent distinctes.

| Question | Si chaque chemin inconnu varie seul | En conservant l'égalité d'octets |
| --- | --- | --- |
| Nombre de chemins contenant `gamma` | 1, 2 ou 3 | 1 ou 3 : C correspond ; A et B, non interrogés pour ce terme, changeraient ensemble. **Exactement deux est impossible** sous ce contrat. |
| `alpha` | Deux correspondances observées (A et B), C non interrogé | Une seule classe de contenu confirmée ; une deuxième reste possible. L'indépendance reste inconnue. |
| `ABSENT_A` | Zéro observé dans A ; B et C non interrogés | Zéro observé en A, absence **déduite** pour B, C toujours inconnu. B ne reçoit pas pour autant une nouvelle recherche ni un résultat M04 observé. |

**Contrôles exécutés :** 5 littéraux vérifiés face à un oracle distinct qui utilise les octets exacts de la fixture, sans les fournir au calcul de bornes. Sur les 27 combinaisons synthétiques « présent/absent/inconnu » des trois chemins, l'oracle exhaustif confirme les 21 cas cohérents ; les 6 contradictions entre octets identiques sont refusées. Pour 14 cas cohérents, au moins une valeur que la méthode par chemin laisse possible devient impossible. Ce ne sont ni 27 essais indépendants ni une mesure de gain d'un modèle.

## Remise et limites

Le calcul expose séparément chemin, contenu exact, étiquette observée/déduite/inconnue et indépendance inconnue. Il ne rend pas une phrase métier vraie, ne crée aucune citation ou permission, ne remplace pas un résultat observé de M04 et ne réutilise pas la [preuve M06 historique](https://github.com/fahimahmedb/JARVIS/blob/387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4/evidence/dot/m06-assurance-continuation-20261217/proof.json) comme décision sur la liaison profilée. Les inscriptions de vérité/famille des dossiers R08 demeurent des règles distinctes. Si la question exige une vraie décision, employer la bonne unité, le bon contrat d'origine et une vérification métier séparée. Ne jamais convertir `NOT_REQUESTED` en zéro, même si une absence est déductible dans un document d'octets identiques.

### Reproduire sans transport

Python 3.12.16, sortie 0, lecture en mémoire aux neuf blobs exacts, aucun modèle ou service. Depuis un dossier contenant les fichiers sous les noms suivants : `python3 -I -S -B r08-literal-support.py /copie/des/pieces`.

| Nom d'entrée | Source | Blob Git |
| --- | --- | --- |
| `m03-vector.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json) | `e805e5053e23449496055b76e8de6807c90b38ff` |
| `m04-terminal.log` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/terminal.log) | `1510ec293333de369fe6f125620deff7c43b0e66` |
| `m04-profiled.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json) | `cfe0d168d7906445c84f1992b338e2624d3d45fb` |
| `m06-prior.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4/evidence/dot/m06-assurance-continuation-20261217/proof.json) | `a6067e01cdc4959e4afbf6f784b1040941d05fd7` |
| `wire-a.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-a.json) | `394209d8bda65e9e4e9f60f0c2d0af9da1747eef` |
| `wire-b.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-b.json) | `3302172287439a10ec41e829547df040cd24f32b` |
| `wire-c.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-c.json) | `fc197c953d26d234ef43398837847c147dec731c` |
| `r08-claim-reference.md` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/9611e63b7c0bdd6f8345596f2729b610cf932a19/evidence/r08/claim-level-evidence-oracle-relay-20261216/RECEIPT.md) | `cc4c4970e459673563bccced9390fb6a0309123e` |
| `r08-independence-reference.md` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/7f53dc2ee7259f4d3e3486951c6e7cb0fcdd8975/evidence/r08/independence-unit-decision-proposal-20261216/DECISION_PROPOSAL.md) | `414005e7cdc0bca1df272be7a60373e6a054e314` |

| Fichier publié | Octets | SHA-256 |
| --- | ---: | --- |
| `r08-literal-support.py` | 11247 | `5cf2a352f3c1e76d28aa08b1090b9dd500e48f87a9679e2eb52a41b44db3d6af` |
| `r08-literal-support-terminal.log` | 2420 | `15f81fcd5f4dfdd3105b3d26326eb2a9da6a2ff02628b2d42e37b1dff1eee3e4` |
| `r08-literal-support.json` | 1859 | `771e52d67804dff16bf10fd2c05f654f93afe970d6b99b36a5736834c4bfe43f` |

**Portée.** Candidat de lecture et de décision DEV, non intégré. Aucun modèle, corpus réel, changement de seuil, autorité, clôture, fichier produit ou `main` modifié.
