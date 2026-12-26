# M01 · ce qui prend réellement du temps sur l’ARM, à partir de TAMIS

Lecture des deux [terminaux et captures natifs de M02 figés ensemble](https://github.com/fahimahmedb/JARVIS/tree/760308ff59e71150609dbab32ad44ddbd9f5ca1c/evidence/dot/m02-tamis-20261218/), sans nouvelle inférence ni accès hôte. Les deux bras ont un code de transport 0, deux réponses HTTP 200, un outil natif en mémoire et zéro serveur après leur postcontrôle. Aucun jugement de qualité n’est porté ici.

| Bras | Total wall (s) | Premier chargement de contexte (s) | Chargement des 2 contextes (s) | Génération des 2 réponses (s) | Reste non attribué (s) | Part du chargement |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| grouped_baseline | 234 | 153.97 | 190.12 | 26.14 | 17.74 | 81.25 % |
| branch_anchor_candidate | 236 | 158.16 | 194.44 | 25.29 | 16.28 | 82.39 % |

Calcul : additionner le temps de préparation des prompts des deux tours et celui de génération ; déduire ces deux sommes du temps global du terminal. Le reste est **non attribué** : le reçu ne décompose pas le chargement du modèle, l’orchestration et la fermeture. Pas de RSS de pointe déduit d’un relevé de mémoire disponible. Le premier contexte compte respectivement 2156 et 2227 tokens ; les chiffres sont propres à ce modèle et à ces captures, non un débit garanti pour d’autres missions.

**Décision plateforme.** Sur ces deux essais, le tout premier chargement du contexte dure déjà cinq fois le bail documentaire nominal de 30 s. La frontière de maintenance utile reste : le worker documentaire ferme et signe son reçu, puis la décision modèle la consomme hors de ce bail, avec relecture de l’autorité avant remise ; pas de hausse du bail pour cacher le décalage. Réduire seulement le nombre de tokens **générés** ne s’attaque pas à la phase qui domine ici (le chargement du texte reçu). Pour un futur essai autorisé, comparer un contexte de lecture rendu plus compact **sans supprimer les faits, réserves et citations décisifs**, sur mêmes faits, budget et modèle ; mesurer séparément première préparation, second tour et sortie, puis laisser M06 juger le contenu. Aucun changement dans PAROI, aucune inférence supplémentaire, aucune recommandation d’exploitation permanente.

[Mesures expurgées](M02-TAMIS-PLATFORM-TIMING.json).

## Vérification séparée sur PAROI, après fermeture attestée

Les [deux bras PAROI natifs](https://github.com/fahimahmedb/JARVIS/tree/b24f41d5a8521b8881371bf580d01b1611604da8/evidence/dot/m02-paroi-20261218) confirment l’ordre de grandeur physique, avec un cas différent et des réponses plus longues. Aucune nouvelle commande ni lecture du verdict intellectuel pour ce calcul.

| Bras | Total wall (s) | Premier chargement de contexte (s) | Chargement des 2 contextes (s) | Génération des 2 réponses (s) | Reste non attribué (s) | Part du chargement |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| first_source | 244 | 152.07 | 187.33 | 39.44 | 17.23 | 76.77 % |
| second_source | 244 | 152.07 | 187.43 | 38.92 | 17.65 | 76.81 % |

Le premier contexte compte 2150 tokens dans chaque bras. Les 152,07 s n’établissent pas une reproductibilité générale ; elles montrent que, pour le même ARM et ces cas, le poste dominant reste la lecture du contexte même lorsque la génération augmente. Les deux instantanés ont été exécutés successivement et le second postcontrôle atteste zéro modèle/socket. Ce commentaire ne constitue ni une évaluation des réponses ni une permission de relancer PAROI, de régler le bail ou de remplacer le contexte.
