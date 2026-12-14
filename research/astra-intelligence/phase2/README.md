# Astra II · Préconstruction appliquée à JARVIS

Reprise autonome du 14 décembre après [la sauvegarde 75b3a16](https://github.com/fahimahmedb/JARVIS/tree/75b3a1651086fe208aac710ac18ebce354fee9ee/research/astra-intelligence/phase2). Les résultats de recherche sont limités au DEV. Le [tableau des pistes](INVENTAIRE.md) renvoie aux sources, coûts et contre-exemples. Voir la [passation](HANDOFF.md) et les [têtes Git et PR de la reprise](evidence/restart.json).

## Raccord de la première requête

L’appui [b7b653a](https://github.com/fahimahmedb/JARVIS/commit/b7b653a0f6adad0d94d9d70b5968dc8c0ba0f5a4) a prolongé le contrôle de requête de la sauvegarde. Réemploi à l’octet près du module `b3270c0dd1f0bff9774deaa837e0c74cf6bcf1bf`, du test `ac8f43ef5fae9b8130d7dd5b5f1f0698bf1bed51` et du [journal du contributeur](evidence/support-f29-wire-none-terminal.log). Le [terminal de référence](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7685084010) distingue le champ `reasoning_effort` observé à `none` sur transport et `medium` sur diagnostic. Accepter une valeur documentée ne permet pas de la changer entre bras. Le comparateur examine également les chaînes décodées et deux échappements JSON du contenu F29 résiduel. Cette vérification ne démontre ni l'absence de toute paraphrase ni un usage par le modèle.

Astra a exécuté `python3 -I -B bundle.py test` sur la composition. Les [six sorties](evidence/patches-wire.log) passent application, import et retrait. Seuls M02, M06 et all ont changé depuis [la série précédente](evidence/patches.log). Les journaux d’appui et d'Astra se rapportent à des opérations distinctes.

## Limites constantes

Aucune activation, aucun nouveau droit, aucun achat, aucune mission de qualification. Ne transmettre ni référence, ni contenu caché, ni décisions du vérificateur au modèle. Aucune conclusion de niveau N4/N5. Les titulaires restent seuls responsables des effets de leurs jalons.
