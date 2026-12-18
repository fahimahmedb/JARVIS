# M06 – reprise avant le premier octet d'une proposition

**PASS DEV de non-réémission, y compris si aucun calcul n'avait commencé.** Revue du candidat [M03 `52a091f5`](https://github.com/fahimahmedb/JARVIS/blob/52a091f5bddb10ffca47ab22374a8bb431135e2f/dev/m03/PROPOSAL-CONTROLLER-RESTART.md), six blobs Git du code neuf validés dans l'assemblage exact. Les deux coupures M03 intervenaient **après** réception d'une proposition ; ce contrôle n'en rejoue aucune. Il coupe le contrôleur **après le vrai COMMIT de la réservation**, visible sur une seconde connexion au même Store SQLite, et **avant le premier octet de proposition**. Aucune prise ni création du processus de calcul. Le harnais exige le code de sortie du **vrai SIGKILL** du seul contrôleur fictif, puis ouvre un nouveau processus. [Sortie brute locale du banc](evidence/before-proposal-ipc-cut-independent.synthetic.json).

Après reprise, même reçu documentaire `7290a188…` relu octet pour octet après retrait du miroir, une tentative, un bail, un marqueur de réservation, zéro point de reprise d'avis. **Aucun calcul relancé et aucun avis restauré** ; une autre tâche admissible finit dans la même file. C'est l'arbitrage intentionnel : l'ancien contrôleur n'ayant pas eu le temps de faire de l'IPC, la réservation conservée ne prouve pas qu'il a calculé ; elle interdit cependant de supposer l'absence d'effet et de rejouer après coupure. L'étape récupérable est la relecture documentaire, pas la nouvelle offre.

| Lieu de la coupure | Point de reprise | Reçu documentaire | Avis |
| --- | --- | --- | --- |
| Réservation commitée, aucun calcul expédié (M06) | 0 | Même reçu relu | Aucun, pas de rejeu |
| Réponse vérifiée mais résultat non commité ([M03](https://github.com/fahimahmedb/JARVIS/blob/52a091f5bddb10ffca47ab22374a8bb431135e2f/dev/m03/evidence/proposal-controller-restart.synthetic.json)) | 0 | Même empreinte, autre admission | Aucun, pas de rejeu |
| Résultat vérifié et commité, avant remise ([M03](https://github.com/fahimahmedb/JARVIS/blob/52a091f5bddb10ffca47ab22374a8bb431135e2f/dev/m03/evidence/proposal-checkpoint-restart.synthetic.json)) | 1 | Même empreinte, autre admission | Relecture sous droit courant ; STOP→RESUME ne l'autorise pas de nouveau |

Le premier montage du témoin indépendant a été refusé avant réservation lorsqu'il utilisait le même verrou que la préparation. La recette publiée sépare les deux transactions comme le vrai contrat ; elle est sortie à 0. Le champ `m05_frame_component` de la sortie est un pin de l'assemblage commun, pas une frame calculée ni une remise ; `m05_release=false` est le constat de ce passage. Ni modèle, ni Oracle, ni réseau, ni appareil, ni restauration d'hôte. Aucun droit Owner nouveau.

**À invalider si** un nouveau processus reçoit des octets de calcul pour cette activation, un point de reprise apparaît sans COMMIT correspondant, le reçu change/disparaît, ou la tâche étrangère à l'activation n'avance pas. Destinataires M03 (distinguer `réservé/incertain` et résultat confirmé), M05 (ne montrer que le statut de relecture, ne pas déduire une remise), M01 (n'en déduire aucune continuité après redémarrage de l'hôte). Pour une future remise réelle, vérifier séparément son commit d'émission et les droits en vigueur ; ne rien réémettre pour combler l'incertitude.

```sh
python3 -IBS dev/m06/verify_m03_before_proposal_ipc.py SOURCE_M03_52A091F --run ASSEMBLAGE_SYNTHETIQUE_EPINGLE
```
