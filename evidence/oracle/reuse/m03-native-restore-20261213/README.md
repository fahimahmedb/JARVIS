# M03 — Pilote opérateur : comparaison de restauration

**Disponible :** comparateur local en lecture seule de deux snapshots SQLite séparés et quiescents, uniquement fixtures synthétiques admises. Aucun service, modèle, réseau, compte, dépendance tierce ou accès Quant nécessaire. Python 3.11+ visé, 3.13.5 effectivement testé. Démonstration : scripts et fixtures dans ce même dossier. Ce n'est pas JARVIS autonome ni un service iPhone.

## Essayer immédiatement

Depuis ce dossier :

```sh
python3 -B pilot_demo.py
```

Trois cas jetables, sans argument ni fichier réel : transfert propre (exit 0, CLEAR_COMPARISON_ONLY), ancienne exécution interrompue (exit 2, BLOCK et ID à réconcilier), pièce jointe modifiée de même taille (exit 2, BLOCK). Le programme de démo sort 0 si les trois résultats attendus sont observés. Dans tous les cas resume_authorized=false. Sortie exécutée : [PILOT-demo.log](PILOT-demo.log).

## Comparer des fixtures préparées par l'opérateur

```sh
python3 -B restore_preflight.py source.db restored.db --source-attachments /chemin/absolu/source-files --restored-attachments /chemin/absolu/restored-files
```

Les racines doivent correspondre aux chemins canoniques enregistrés dans chaque DB. Aucun lancement sur une DB active ou un projet réel. Le contrôle compare les identités et certains champs contractuels de tâches/runs, liens, commentaires, métadonnées et octets de pièces jointes, absence des claims ciblés et des abonnements importés. Un résultat CLEAR_COMPARISON_ONLY est une comparaison positive limitée, jamais une autorisation de reprendre ni une certification complète. Le programme ne fournit pas la quiescence, la politique STOP, les preuves d'effets externes, la protection OS ni une garantie contre des writers concurrents.

## Preuves et limites

13/13 tests SQLite sur fixtures : [GREEN-attachment.log](GREEN-attachment.log), dont 8 précédents ; [GREEN-local.log](GREEN-local.log). Code comparateur inchangé (blob 80653df61f35b492772ded997d9319ddb5e1b7c5). Extrait upstream exact _snapshot_db/_scrub_local_state : Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, kanban_transfer.py L62–105 ; [licence et notice upstream](../../../../deploy/hermes/upstream-reference/LICENSE). Les règles de relocation aval sont reproduites sur fixture ; import Hermes complet non exécuté dans ce pilote. Aucune revue indépendante revendiquée.

**Expérimental :** essai complet de restauration native Oracle, avec candidat sur [branche M03](https://github.com/fahimahmedb/JARVIS/blob/34bb0b7f78b55efd688fa67999ff549b8d8e607f/evidence/oracle/reuse/m03-native-restore-20261213/restore-dev.sh), non intégré à ce pilote et non lancé par ces scripts. Au contrôle Oracle PID 825853, préparation M02 825678/825689 et processus dédié 825843 présents : aucun essai concurrent.

**Non disponible :** reprise automatique des effets, STOP global/projet opérationnel, exécution continue sans chat, service permanent, interface iPhone, projets réels et niveau senior démontré. Les objectifs H01–H06 et INT01–INT07 restent inchangés. Aucun coût additionnel engagé.
