# M03 S02/T2 — préflight de dépendance nouvelle

**Verdict :** PASS_SCOPE_M03_S02_T2_REFERENCE_ORACLE_ONLY / FIXTURE_PRIORITY_UNDERSPECIFIED / NO_CHANGE_REQUIRED_IN_PRODUCT.

## Base et périmètre

- Base main vérifiée avant création de branche : b6efae1fdc6cbc9824930b95c6a68a7d07e8cc13.
- Besoins M03 : docs/oracle/m03/02_BESOINS.md, blob 7518571772fd10f4e139e791abcfb44eb21eda7e.
- SFD M03 : docs/oracle/m03/03_SFD.md, blob 99a8fec59204f49cb4bcb69516afae1b39f4db23.
- Stratégie T2 : docs/oracle/m03/04_STRATEGIE_TESTS.md, blob e03be74f55af497bd16dfaa9f65863d69dd3bea7.
- Lot distinct du préflight S01/T1 et de F24/R4 ; complémentaire, mais dans la même famille S02, du test de graphe S02/S04/S01 #7734619454 (invalidation de a et descendants, conservation de z). Scénario T2 différent ; ce reçu ne remplace pas ce test et ne constitue pas une qualification du projecteur produit. Aucun fichier de PR20, de M05/M06 ou d'un autre titulaire modifié.
- Aucun code produit, Astra, Hermes, modèle, runtime, hôte, projet réel, permission, service ou effet partagé utilisé.
- Aucune modification de main ou d'ETAT.md ; aucune fusion, activation ou dépense.

Le contrôle de collision GitHub n'a trouvé aucune branche ni reçu T2 équivalent. La dernière observation M03 sur #21 au moment du contrôle était le terminal F24/R4 #7736546893 (13:27:35Z), suivi de l'addendum transverse #7736583499 (13:28:54Z). Cela ne prouve pas l'arrêt physique de l'ancien chat ni une quiescence globale.

## Exécution réellement effectuée

Python 3.13.5 ; commande `python -I -S -B reference_oracle.py`, exit 0, stderr 0 octet ; exécution en scratch local avec la bibliothèque standard uniquement, sans import de code produit. Un premier essai `python -I -B` a émis un traceback d'initialisation artifact_tool non lié au script malgré exit 0 ; le run isolé avec `-S` l'évite et constitue le journal publié.

- Script : reference_oracle.py — 2 878 octets, Git blob dd5aa141cfffb1fd1020592e5e545fc63ec73531, SHA256 8755b3accff49a4bf973f0e8fa641c2123c0d477a8ac0eb083e89733a11a2198.
- Journal : reference_oracle.log — 422 octets, Git blob 49d205e561cf48a27c2a31681599a04b237d7d45, SHA256 e2985ae1cfeba72be74c6f0b648faa234313e28193aa094b274e0f7e033575e5.
- Résultat : 12/12 assertions.

Résultats :
1. A1 reste une preuve terminée et n'est pas réintroduite dans les tâches à exécuter.
2. Après découverte de P, seuls P et B sont admissibles ; A2 reste bloquée.
3. Trois ordres topologiques sont possibles : B→P→A2, P→A2→B et P→B→A2. Dans tous, P précède A2.
4. Le cycle A2→P→A2 est rejeté.
5. Si P échoue, B reste admissible et A2 reste bloquée.
6. Après preuve valide de P, A2 et B deviennent admissibles.

## Challenge et correction minimale

Le contre-exemple du cache de disponibilité montre qu'une ancienne liste ready contenant A2 pourrait autoriser à tort son exécution après l'arrivée de P. La disponibilité doit donc être recalculée après l'événement matériel, avant tout effet.

La première sortie locale annonçait 11/11 avant toute publication, alors que le script contient 12 assertions. Cette incohérence a été corrigée en 12/12, puis le script a été réexécuté avant publication. Aucun critère produit n'a été changé.

## Limite de la fixture

T2 ne fournit ni priorité comparative, ni valeur, ni échéance, ni durée de B. Le fait que P exige une unité ne suffit pas à choisir entre P et B. Le préflight établit les invariants de dépendance et de préservation, pas une décision optimale ni un comportement produit.

**Décision :** conserver les deux choix P/B comme branches admissibles jusqu'à fourniture des faits de priorité pré-enregistrés. Ne pas inventer un ordre, une durée, un score ou un seuil. La sélection opérationnelle reste UNKNOWN ; la fixture doit être complétée par BA/QA avant de qualifier le choix adaptatif.

## Prochain geste

Quand les données de priorité et les paramètres de calendrier seront gelés, exécuter le test discriminant sur le consommateur M03 réellement intégré et épinglé, avec un oracle indépendant. D'ici là, PARK de la sélection P-versus-B ; les invariants de dépendance sont couverts uniquement par cet oracle de référence.
