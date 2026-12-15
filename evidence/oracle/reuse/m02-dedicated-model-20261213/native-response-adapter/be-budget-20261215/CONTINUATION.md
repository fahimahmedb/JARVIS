# M02 — consommation du correctif budget B/E (DEV)

État réconcilié au 15/12/2026 :

- Le garde du budget initial est déjà réalisé et archivé dans [INITIAL.md](INITIAL.md) : candidat DEV `4043b3bf05489b27295e59bae471bf7ab9ae1ecf`, 5/5 tests MockTransport, avant tout mock count/send sur les budgets invalides.
- La composition deux tours est déjà réalisée et archivée dans [TWO-TURN.md](TWO-TURN.md) : 5/5 nouveaux tests, budgets indépendants, historique réponse+feedback exact, pas d'inférence.
- L'ancien `EXCHANGE-RECEIPT.md` et `exchange-final.log` décrivent le raccord antérieur 13/13 ; ne pas confondre avec les deux lots budget ni additionner leurs comptes.
- Challenge supplémentaire : `RequestCapture` gelée conservait une référence `httpx.Request` mutable. Le garde revision acceptait un corps capturé à 96 alors que l'objet susceptible d'être envoyé pouvait être modifié à 4096.
- Correction minimale versionnée dans PR23 et répliquée ici : source blob `e8ff5b605246fb20f3620d279cfc2e949459a6d1`, test blob `7311131822860b0bf3b26586fde33c39ef1450be`. Le garde relit méthode/URL/contenu de l'objet Request avant de valider la révision.
- Scratch ciblé : contre-exemple pré-fix reproduit ; nominal conservé et mutation corps/méthode/URL refusée 3/3. Aucun réseau/modèle/dispatch. Le nouveau test versionné n'a pas été exécuté dans la suite complète.

Reçu : [REVISION_REQUEST_CAPTURE_GUARD_20261215.md](../REVISION_REQUEST_CAPTURE_GUARD_20261215.md).

Prochain lot utile : revue distincte puis intégration du garde à la frontière de send du caller effectivement admis, avec le même objet Request envoyé sans mutation. Ne pas transformer le PASS du garde DEV en preuve d'intégration, d'autorité, d'atomicité ou de qualité du modèle. C2 reste gelée/non exécutée ; ne pas rejouer le candidat historique.