# M05/R07 – réalignement du 17 décembre à 18 h 05

Mandat de référence : [main à 18 h 04 min 59 s](https://github.com/fahimahmedb/JARVIS/blob/eec852a9579c343bd26b391ebfaa1d9864e9fd73/docs/JARVIS-Realignement-Agents-2026-12-17.md#m05), blob `8892008c24d335f1de054f56235dbee350e92921`.

## Écarts et correction

1. **Choix trop étroit.** Le renderer se limitait à `git.source`, ce qui pouvait masquer un échec important d’un autre outil. Il suit désormais les catégories bien formées sur les cinq outils : contradiction, échec consigné, preuve manquante, puis seulement recommandation d’usage en pilote. Pour un choix utile, il vérifie sous le même droit les renvois des outils qu’il cite, refuse les récits ou catégories non établis et conserve les compteurs si l’avis doit rester masqué. Aucun texte libre ni alias interne du producteur n’est recopié. Aucun mécanisme ne déclenche la prochaine action.
2. **Attribution incomplète.** La remise précédente présentait honnêtement un avis M04 mais ne consommait pas la version validée par M02. M05 peut désormais exercer la [règle déterministe M02 exacte](https://github.com/fahimahmedb/JARVIS/blob/a117d225dc83be01f8982c6a80d63bca101ec580/dev/m02/l06_tool_judgment.py). Elle ne lit que l’avis vérifié de la demande courante, sous la même garde que les citations et le reçu natif. Préparation et remise la recalculent ; les références indiquées doivent être les mêmes. Une règle absente, indéterminée ou portant sur un autre fait n’ajoute aucune confirmation M02. Elle ne représente ni un résultat Qwen ni un jugement M02 stocké et aucun appel distant n’est tenté. Au retrait du droit, l’écran est totalement neutre.
3. **Frontière réelle.** Le réveil du worker, la composition de la décision, les requêtes au vrai middleware en mémoire et l’ancien test iPhone d’accès ne constituent pas une réception sur le canal privé. Le banc n’élargit pas le droit de route. Ne pas répéter l’ancien test d’accès ni faire une autre maquette à sa place.

## Vérification et consommation

- [Six scénarios corrigés sur les cinq outils](cross-tool-corrected-receipt.json). Le [banc M04 avant correction](https://github.com/fahimahmedb/JARVIS/blob/61f38eb375f06f7122d837a9043ad5d833f31103/dev/m04/evidence/cross-tool-advice-before.synthetic.json) trouvait trois conseils mal orientés et deux avis à tort indisponibles. Le même réveil natif et la vraie garde M05 produisent maintenant les six avis attendus, avec le même comptage : un échec de git.manifest ou task.verify passe avant la piste git.source, aucune preuve de python.syntax n'est inventée, et la contradiction sur project.status reste prioritaire face à un échec d’un autre outil. Sans identité de preuve sûre, l’avis reste indisponible plutôt que de présenter des constats liés comme des essais indépendants.
- [Avis M02 et base M03 courante](bound-m02-rule-receipt.json). Deux vrais compagnons récupérés après arrêt du processus, 7/19/3/3/3 dans les deux cas, deux décisions attendues. Référence d’un autre outil : avis M04 vérifié seulement. Révocation après préparation : neutre, aucun chiffre ni conseil. Un échec archivé que la règle ne sait pas juger reste M04 seul sans appel de secours.
- [Réveil M03 → vrai HTTP local → décision M04 confirmée M02](native-wake-m02-browser-receipt.json). Un bail et une tentative, même reçu M03 après retrait des sources. Le seul changement du corps authentifié déjà vérifié est une mention explicite de la règle M02 sans modèle. Aucun appel réseau, outil ou modèle pour cette règle. Aucune nouvelle mesure WebKit ou iPhone.
- Les quatre anciens corps HTML sans option M02 sont restés identiques octet pour octet lors du contrôle de régression ; 8/8 contrôles de garde. Les deux états d’échec et d’absence de preuve restent à compteurs égaux avec des recommandations distinctes.

Rejouer les tests locaux d’avis après assemblage M03/M04 et M02 ci-dessus :

```sh
python3 -B dev/m05/lease-readback/test_bound_m02_rule.py
```

Pour la variante du vrai middleware, reprendre la recette [réveil M03 et HTTP](NATIVE-BROWSER-HTTP-DEV.md)
et ajouter `--native-wake --m02-rule` à la commande. Ce mode utilise le producteur M04
`c080e55` de la référence de réveil ; le test métier d’échec utilise `16d050e`.

Pour les six cas transverses, le runner M04 exact (`61f38eb`, overlay M03 `fcc27e2` et
code M05 de cette branche) se rejoue avec
`python3 -B -m dev.m04.cross_tool_advice_fixture --view-expectation corrected`.

**Limite utile :** aucune URL à donner au propriétaire tant que le service n'est pas accessible
par un vrai gateway privé admis partageant l’autorité du destinataire jusqu’à la remise locale. M01 pilote le
démarrage du service, M03 confirme l’identité du reçu, M05 vérifie la destination et M06 peut
relire les témoins. Rien n'a changé sur Oracle, l’iPhone, les droits, STOP, C2 ou Quant.
