# M03 S01/T1 — préflight du scénario stratégique (référence synthétique seulement)

**Base** : main `03549909144c30fbf7551e6e5c5078b7496fa24f`.  
**Sources canoniques** : `docs/oracle/m03/03_SFD.md` blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`; `docs/oracle/m03/04_STRATEGIE_TESTS.md` blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`, cas T1.  
**Portée** : vérification de cohérence du scénario T1 et de ses hypothèses de calendrier. Aucun code produit, Astra, Hermes, modèle, runtime, hôte, projet réel, permission, service ou effet partagé n'a été exécuté ou modifié.

## Exécution observée

Python 3.13.5, commande `python -I -B reference_oracle.py`, sortie exit 0, 5/5 assertions. L'oracle énumère les permutations topologiques d'un portefeuille synthétique, capacité sérielle 1, tâches non préemptives par hypothèse explicite.

- **Nominal canonique** : A1→A2, B1 indépendant, durée 2 chacune, deadline A=5, B=8. Seul ordre faisable : A1 [0,2], A2 [2,4], B1 [4,6]. Les deux deadlines sont tenues.
- **Variante illustrative, non canonique** : deadlines inversées/resserrées A=8, B=3. Seul ordre faisable : B1 [0,2], A1 [2,4], A2 [4,6]. Cela montre qu'un ordre A-first codé en dur serait incorrect ; cette variante n'est pas une nouvelle valeur normative.
- **A bloqué** : hypothèse supplémentaire A1 libéré à t=2, tâches non préemptives. Aucun ordonnancement complet ne respecte les deux deadlines. Le meilleur effort B-first termine B1 à 2, A1 à 4 et A2 à 6 : A manque sa deadline 5.
- **Contre-factuel** : si A1 se libère à t=1 et B1 est préemptible, B1 [0,1], A1 [1,3], A2 [3,5], B1 [5,6] respecte les deux deadlines. Il ne s'agit pas d'une propriété du produit.

Pins locaux : script Git blob SHA1 `d4e2eb494c1d28b9a658d216dfe9bb45f50d9a11`, SHA256 `f9f01711a35f2e32290694235770a3ddd0e8aa5a1a1fb36b117901e7916ab1f1`; log Git blob SHA1 `e5ddcc005852dee8a323395cb3c97e2fafa770ea`, SHA256 `d45b694494d8983e62c523f4a67b306664ce2ccbc5dbe51397da0adf84324121`.

## Conclusion limitée

Le T1 existant décrit « ré-arbitrer si A est bloqué » sans fixer le moment de résolution du blocage ni la préemptibilité de B1. Ces deux variables changent matériellement la faisabilité et le choix adaptatif. Le résultat est donc **ambiguïté de fixture**, pas défaut produit. Avant un test du comportement adaptatif, la fixture QA doit figer l'événement de déblocage et la préemptibilité (ou explicitement définir la variante bloquée comme un cas distinct).

Les valeurs A=8/B=4 et la priorité OWNER/équité sont citées dans T1 mais ne sont pas consommées par ce petit oracle ; elles ne sont donc pas testées. Aucun score, seuil, agrégateur ou règle de promotion n'est proposé. Aucun changement de SFD, stratégie, critères, ETAT ou main.
