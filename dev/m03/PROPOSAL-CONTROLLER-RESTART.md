# M03 DEV · reprendre après la coupure du contrôleur de proposition

Base #140 `4ee463f1a6c28d3cc1f9e1cfc8ff58145358696f`, mandat `9f200a97bd3ec0813edf5fa119296fa4509384fb`. La [chaîne locale](COMMON-PILOT-SAME-ACTIVATION.md) dissociait déjà producteur, worker, calcul et remise, mais son ticket supposait **le contrôleur toujours vivant**. Ce lot traite cette lacune de reprise indépendamment de M05. Il n’ajoute ni deuxième file, ni bail documentaire, ni ordonnanceur, ni droit d’exécution.

## Comportement et preuves

Le journal du **Store natif existant** enregistre une réservation unique de l’offre fictive, ancrée à l’admission signée persistée, au même reçu et au seul outil `git.source`. Les octets de calcul ne sortent qu’après le COMMIT sous une nouvelle vérification ; un rollback ne lance rien. L’événement signifie « peut avoir été offert », ni terminé ni remis. Un nouveau fil ou une nouvelle preuve de lecture ne l’efface pas.

Deux exécutions locales distinctes avec le paquet fictif M01 exact ; même scénario papier et même reçu déterministe, deux admissions distinctes :

| Coupure réelle du contrôleur DEV avant toute remise | Après reprise |
| --- | --- |
| [Proposition validée, résultat privé non commité](evidence/proposal-controller-restart.synthetic.json) | Reçu natif `7290a188…` relu octet pour octet ; aucun conseil restauré ni aucun calcul relancé. Le travail ordinaire d’un autre projet fictif termine. |
| [Proposition validée et point de reprise réellement commité](evidence/proposal-checkpoint-restart.synthetic.json) | Même reçu relu. Le résultat borné est revalidé dans deux transactions **neuves** sans processus de proposition. Nouveau droit ou STOP→RESUME ne réactive pas cet ancien avis ; le reçu reste lisible sous droit. Le travail indépendant termine. |

Le point de reprise contient uniquement la proposition non exécutable déjà vérifiée et ses empreintes, jamais le wire brut ni une autorisation de livrer. Le contrôle réutilise la question signée, l’admission du Store, les faits M04 et la validation M02. Si plusieurs états existent ou si un lien manque, il ne restitue pas d’avis. **Une tentative documentaire, un seul bail et une réservation de calcul par cas** ; le second statut documentaire n’inclut pas le bail de la tâche indépendante.

Commandes : `python3 -B dev/m03/common_proposal_controller_restart.py [--with-checkpoint] <assemblage-exact>`, avec le [harnais du paquet déjà épinglé](https://github.com/fahimahmedb/JARVIS/blob/9ce13e3599b50f5449516ec87dafbe4426d9b8a6/dev/m03/packaged_trial_readback.py). Le contrôleur provisoire est réellement tué par SIGKILL dans chaque cas ; 34 tests de régression file/ordonnanceur/contrat de question et IPC verts. Scratch détruit à la fin.

Aucune restitution M05 ni ouverture réelle, aucun modèle, accès, Oracle, appareil ou coût modifié. Ce lot n’établit ni la persistance après redémarrage de l’hôte ni une remise reçue. Le [minuteur natif M01](https://github.com/fahimahmedb/JARVIS/blob/0cb21d5c2f52aa12925ed511b1e7a41588a3e2e8/dev/m01/document-worker-closure/packaged-service/timer-proof/corrected-oracle-timer-terminal-20261218.json) est une preuve distincte. Aucun geste Owner requis pour cette reprise DEV.
