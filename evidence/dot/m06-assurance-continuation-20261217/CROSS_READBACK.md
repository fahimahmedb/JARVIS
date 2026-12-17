# M06 — réconciliation des archives du nouveau D04-v1

**Trois flux M04 concordent avec trois citations M06 sur le sujet `98c75a6f…`. Les preuves proviennent de deux exécutions. Aucune clôture.**

[Comparateur](reconcile_wires.py) · [Sortie 0](cross-readback.json) · [Empreintes](CROSS_SHA256SUMS). Comparaison en lecture seule Python 3.13.5, `-I -S -B` ; aucune nouvelle exécution des parcours M03, M04 ou M06.

| Champ d’entrée JSON | Octets exacts |
| --- | --- |
| `vector` | [Vecteur M03](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json) |
| `m06` | [Preuves de citation M06](https://github.com/fahimahmedb/JARVIS/blob/387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4/evidence/dot/m06-assurance-continuation-20261217/proof.json) |
| `m04_terminal` | [Terminal et remise de M04](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/terminal.log#L1-L15) |
| `wires` | [A](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-a.json), [B](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-b.json), [C](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-c.json), dans cet ordre |

Passer ces **chaînes brutes UTF-8**, non des objets JSON décodés puis réencodés, au comparateur via stdin (liste pour `wires`). Les chaînes des fichiers M04 coïncident octet pour octet avec le terminal. Sept blobs du lot M04 ont par ailleurs été recalculés. Les trois SHA-256 bruts et les trois SHA-256 de JSON canonique, les empreintes des trois requêtes exactes et le sujet de la livraison concordent. Les trois citations publiées viennent d'une vérification M06 séparée, aucune identité réelle de bail n'en est déduite.

## Le verrou M03 est négatif, pas une clôture positive

La [barrière M03 suivante](https://github.com/fahimahmedb/JARVIS/blob/9711cb5231d4299b879235555a1df4853d6ce921/evidence/dot/m03-bundle-fence-20261217/RECEIPT.md#L7-L24) a été relue indépendamment : neuf blobs de base et deux patches reconstitués en mémoire ; postimages Core `3a6081115f5e616ccfd66a6b84ca446a709d7ac5` et Supervisor `c96bd43fce9ea9127fceeff18bc77f6eeb53315d`, syntaxe vérifiée. Les journaux sont cohérents avec cinq échecs ciblés sur huit avant le correctif et vingt cas conformes après, sans rejeu M06. Le garde refuse de créditer le calcul local et de relancer une tâche liée, **si l'événement de liaison est présent**. Ces preuves ne peuvent pas être transférées à une restauration antérieure au marqueur ou à un historique incomplet. [R4 historique](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/evidence/m06/F24_POST_SNAPSHOT_EFFECT_DEV_20261213.md) avait établi un cas analogue sur une fixture d'effet postérieur au snapshot, pas sur D04.

**Condition de la prochaine tranche :** si la garde et la clôture positive disposent d'un candidat explicitement admis, observer, dans la même tentative, le bail M03, les octets lus M04, la preuve M06 séparée et le refus lorsque cette preuve manque ou change. Ne pas activer un chemin positif par la seule concordance de ces archives. Si l'événement ou la preuve de réconciliation a disparu, garder l'effet UNKNOWN et n'émettre aucun replay. Aucun changement de code d'exécution ou de droit.
