# M04 / R08 | Refuser un plan documentaire incompatible avant le bail

**17 décembre 2026 · Mesuré en DEV · profil proposé, aucune intégration.** [Profil canonique](profile.json) · [Contrôle](preflight_m04.py) · [Témoin](check_preflight.py) · [Sortie](preflight-terminal.log)

Le [raccord sous bail déjà pris](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/RECEIPT.md) a confirmé l'écart : le prototype M03 décrit jusqu'à six recherches par source, le producteur M04 n'en accepte que quatre par appel. Attendre la lecture gaspillerait un bail. Ce candidat applique le contrôle au plan d'origine avant préparation/acquisition, sans modifier M03 ou M04. Aucune recherche n'est coupée, scindée ni inventée.

## Critères et observations

- **Profil `D04-FIND-MANY-4/1` :** quatre recherches au plus, un seul groupe par source, toutes les pages avant les recherches. Zéro recherche signifie `NOT_REQUESTED`, pas un résultat nul. SHA‑256 canonique du profil : `6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415`.
- **Comparaison appariée de 343 plans** : les mêmes trois chemins reçoivent chacun 0 à 6 requêtes. Le parseur M03 accepte les 343 plans ; le profil M04 en retient 125 et en refuse 218. Pour la limite positive, trois vraies projections M04 à quatre termes ont été produites et vérifiées. C'est l'énumération complète de ce petit domaine, pas une fréquence d'usage, un benchmark ou une preuve de performance du modèle. La règle de quatre est également lisible dans le vérificateur de citation M06 épinglé ; ses citations ne sont pas rejouées ici.
- **Budget de 128 observations locales**, distinct d'une limite HTTP : une page ou une projection `FIND_MANY` compte pour une unité. Le nominal D04 coûte 8. Le contrôle fait passer 128 (63 pages par chemin A et B, une page pour C vide, une recherche) et refuse 129. A et B coûtent chacun 63 même quand leur blob est identique. Pour un texte UTF‑8 de 32 768 octets, le plafond naïf octets/16 384 prédit deux pages, mais le découpage canonique en exige trois.
- **Plan périmé, source absente ou octets différents** : refus observés. L'estimation ne déduit pas la taille du seul SHA ; elle requiert les octets déjà vérifiés dans la préparation du propriétaire, sans refaire de lecture transport. Si le propriétaire ne fournit pas encore ces éléments, le budget reste inconnu.

## Raccord proposé

Le titulaire M03 fixe cette empreinte de profil séparément de l'enveloppe de la demande, exécute `query_plan` **avant** de préparer les sources, puis `observation_plan` avec les octets de la préparation légitime **avant** d'acquérir. Il reverra le plan avec l'autorité en cours avant tout effet. Le seuil qualifié ici concerne seulement le périmètre synthétique épinglé. Le succès du profil ne donne aucun droit de lire, aucune garantie de temps ou de GET, et n'autorise ni un claim réel ni `finish`. Le nombre de GET dépend notamment du cache, de la profondeur des chemins et des vérifications de HEAD ; ce n'est pas le nombre de projections.

## Reproduction

Le [témoin](check_preflight.py) a tourné avec Python 3.12.16 et les octets exacts en mémoire, sortie 0, 10 blobs d'entrée et postimage M03 rehashés avant et après. Le système est en lecture seule, sans Store, réseau, service ou modèle. Déposer les fichiers d'entrée sous les noms suivants, plus le candidat `preflight_m04.py`, puis lancer `python3 -I -S -B check_preflight.py /chemin/vers/pieces`.

| Nom d'entrée | Source | Blob Git |
| --- | --- | --- |
| `jarvis/__init__.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/__init__.py) | `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51` |
| `jarvis/core.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/core.py) | `b9b480dbcf5847aefcf73803223a67473f65b57d` |
| `jarvis/model.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/model.py) | `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4` |
| `jarvis/memory.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/memory.py) | `74fe8113f3512d58450d3342d33ed8cdaebd8d56` |
| `jarvis/supervisor.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py) | `4be0ec9cee0976e6d5ea779a7c73b6a48155864f` |
| `jarvis/hermes_document.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py) | `0fb21b03a364f84774ef4c25f3697fefb11547b9` |
| `proposal.patch` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/proposal.patch) | `3ad729ac64014e6ce5cc158c59b49d07a873794e` |
| `fixture_vector.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json) | `e805e5053e23449496055b76e8de6807c90b38ff` |
| `consumer_m04.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/consumer_m04.py) | `aacb6c05b2c581988a15d2b218b828246a1f51b5` |
| `m06_verifier_source.py.txt` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/2899971e7cc2a746dea645530cbf732184433990/tools/m06_l10_native_find_dev.py) | `b378c99e4814f1982f9f681756fd27730f98653a` |

| Fichier | Octets | SHA-256 |
| --- | ---: | --- |
| `preflight_m04.py` | 3780 | `6f99549026e90bfe8daa3684f272c6a08e389c2ea961d87bad4634f3fdd645fc` |
| `check_preflight.py` | 10025 | `686016c519a030951772e8a7fb66f8b7221004eeb10e0e12ccb8625763220193` |
| `preflight-terminal.log` | 1178 | `4e94b733d67b617266de984673ba1cb66e7630f8bf0694f0196eb0afb9b566cb` |
| `profile.json` | 441 | `6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415` |

**Portée.** Profil de compatibilité et comptage seulement. Aucun registre, droit, ajustement de seuil existant, projet réel ou modification du code produit n'en découle. Le raccord de la preuve M06 exacte à la clôture reste une décision et une intégration distinctes.
