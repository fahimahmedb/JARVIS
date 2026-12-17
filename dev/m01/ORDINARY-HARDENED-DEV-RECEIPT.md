# M01/M03 — Le service ordinaire ne doit pas rejouer une tentative ambiguë

La recette du paquet ordinaire V0.1 passait ses 13 tests, mais son ancien moteur remet en attente une tâche dont le bail a été révoqué par STOP. C’est différent du comportement établi dans le moteur DEV durci de M03 : la tentative passe en quarantaine `BLOCK / STOP_EFFECT_OUTCOME_UNKNOWN`, même après RESUME. Le vieux détenteur du bail ne peut rien livrer. Une autre tâche locale admissible continue.

| Recette isolée, nouvelles files temporaires | Résultat observé |
|---|---|
| Recette V0.1, ancien moteur `f4c015a` | 13/13, ancien comportement explicitement exigé |
| V0.1, seul moteur remplacé par `140a8675` | 12/13 ; l’ancien test attendait `PENDING`, résultat réel `BLOCK` |
| Même moteur durci et assertion corrigée | 13/13 ; le reçu ambigu reste absent, un travail indépendant aboutit |

L’[écart DEV](ordinary-hardened-stop.dev.patch) fixe le nouveau pin et l’assertion. Il est destiné à une **copie de recette** du [paquet ordinaire non installé](https://github.com/fahimahmedb/JARVIS/tree/dev/dot-m01-ordinary-service-20261217/deploy/ordinary), avec le `jarvis/core.py` exact de [140a8675](https://github.com/fahimahmedb/JARVIS/blob/140a8675c4dabe33fc54e55e479613f9bb9f902d/jarvis/core.py), blob `9c914a02b8f8eeab79556da94d29b55ba4b4269e`. Ne pas appliquer seulement le changement de pin sans sélectionner ces octets : le builder refusera. Cette recette ne démontre ni migration d’un Store existant ni réception d’une vraie mission.

Les scripts d’installation n’ont été exercés que face à des doubles locaux. Aucun service ni paquet existant, Oracle, Quant ou branche `main` n’a changé. Pas de nouvelle publication binaire.
