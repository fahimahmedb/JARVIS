# Contrastes prévus avant exécution

## G01 · M03 avec M06, R08 et M01

Hypothèse. À qualité et coûts identiques, garder toutes les affectations non dominées de la primitive Astra II élimine le choix par ordre d’arrivée qui peut survivre au contrôle statistique de III et au lien de provenance R08. [Diagnostic exact](https://github.com/fahimahmedb/JARVIS/commit/ddc9d9e2) et [stress sur extrait](https://github.com/fahimahmedb/JARVIS/commit/8c10e1f9) déjà établis. Nouveau contraste sur les modules entiers avec preuves favorables DEV et le véritable `bound_choose` du [lot #7732717775](https://github.com/fahimahmedb/JARVIS/commit/ae7f6f68). Ne pas modifier le propriétaire, la préférence, la capacité ou la garde statistique. Pas d’autorisation émise.

- Référence et candidat sur les mêmes offres. Exiger une préférence en présence de plusieurs affectations fortes à vecteur égal, préserver la décision en cas de choix unique, refuser une preuve de périmètre distinct. Vérifier inversion, pertes de capacité, liens entre tâches, origine partagée, absence de solo, veto et STOP.
- Énumérer indépendamment sur 1 000 tableaux de graine 161201 et confronter les options complètes aux capacités, coûts, graphe et dominance. Aucune option absente, invalide ou dupliquée. Conserver UNKNOWN au-delà de 256 vecteurs. Comparer ordre direct/inversé. Vérifier l’extrémité de 4 096 affectations, sans exiger une accélération.
- Mesurer médiane locale et pic Python séparé sur petite décision, trois paires et extrême. Rapporter le surcoût même si le candidat perd. Un échec est conservé. Aucune généralisation sur la qualité de vrais agents.
