# M02 — appui : autorité consommable une seule fois (DEV)
13 décembre 2026. Main 2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab, M02 base c79d950f0810f31763ac0d1a11b969143622c103. Challenge M02 PR23 7679781339 accepté : 2 historiques sur 18 n'ont pas la garde unité/UID avant copie. Fence coopérative seule PARK, pas de test Oracle de ce sujet. AGENTS aea43a87b1bea4824327f5b6037697f4e41adb59 exige une frontière commune ou cessation réelle ; C2 88245cffa2522901ce25c4199c18b7e1ef5c199f gelée, aucune nouvelle exécution.

## Résultat nouveau
Source [one_shot_authority_dev.py](one_shot_authority_dev.py), blob 8b98fd4ce36ee944705c2384270282a98ea9784c, commit b7980e553d9114d027eba275b7fa8f50365e8b5d. SHA256 b68f1a21ec00b656cc2c6535ec62af017138b7b6a7af7f2ee7a778565f8fdc45. Ce code ne lance aucun service et ne change aucun droit. Primitive de claim atomique O_EXCL, répertoire root 0700, fichier 0600, fsync fichier/répertoire. Échec après création => consommation conservée, aucun réarmement automatique. Le scope durable dépend d'un FS local fiable et de tous les ancêtres protégés ; pas de garantie coupure physique ni de contrôle de chemins arbitraires. Pas un nouveau dispatcher, ni un mécanisme d'authentification.

Exécution réelle dans conteneur Linux local root, Python3.13.5, setpriv présent, sans réseau ni hôte projet. python3 -I -B one_shot_authority_dev.py, PID662 exit0. Sortie primaire (avertissements fork reproduits) :
```
PID 662 PYTHON 3.13.5
/tmp/jarvis-m02-auth-dev.gG0mPevY/one_shot_authority_dev.py:53: DeprecationWarning: This process (pid=662) is multi-threaded, use of fork() may lead to deadlocks in the child.
  pid = os.fork()
PASS_ATOMIC_ONE_SHOT_REAL_PROCESSES [0, 17] [672, 673]
/tmp/jarvis-m02-auth-dev.gG0mPevY/one_shot_authority_dev.py:66: DeprecationWarning: This process (pid=662) is multi-threaded, use of fork() may lead to deadlocks in the child.
  pid = os.fork()
PASS_CRASH_CONSUMES_AUTHORITY_NO_AUTORETRY 674
PASS_UNPRIVILEGED_READ_DELETE_CREATE_REFUSED
OBSERVED_SHARED_ROOT_CAN_RESET_FIXTURE
PASS_OWN_SCRATCH_REMOVED
PASS_SCOPE_LOCAL_AUTHORITY_PRIMITIVE_ONLY
VERIFY_EXIT=0
```
Le warning fork concerne le test, pas une recommandation de fork dans le service réel. Deux concurrents réels : un seul claim, second refusé. Crash simulé après claim, avant travail : retry refusé. Un vrai processus UID/GID65534, groupes retirés et no-new-privs, a subi trois refus OS (lire, supprimer, créer). Contre-exemple décisif : root partagé peut réinitialiser ce même fixture ; aucun verrou logiciel dans le même domaine root ne constitue une frontière d'autorité. Le code publié est identique au blob calculé localement, pas une exécution de GitHub. Scratch source supprimé après pin et tous les quatre PID absents (PASS_SUPPORT_SOURCE_SCRATCH_CLEANED / PASS_TEST_PIDS_ABSENT).

## Raccord minimal proposé, conditionnel
Ne pas installer le prototype ni multiplier les verrous. M01 doit établir si le canal OWNER indépendant est réellement préservé et si l'on peut retirer aux canaux agents existants la capacité de lancer du root arbitraire (direct et indirect, notamment Mac/SSH, lxd/docker, autres clés et chemins d'administration, sans lire les secrets ni contourner les refus). Cette vérification doit être ciblée sur la possibilité d'une correction effective, non un audit global.

Si cette séparation est réellement réalisable : réutiliser le service systemd existant comme seule porte d'exécution d'un sujet C2 fixé par le contrôleur. Autoriser les agents concernés seulement à demander ce lancement exact (sans argument/chemin/environnement contrôlé par eux, sans shell privilégié, pas de possibilité de réarmer le claim ou d'éditer le code piné). Ne pas introduire d'autre ordonnanceur. Claim à consommer avant tout effet partagé, sous contrôleur indépendant, état protégé, conserver jusqu'à réconciliation et décision de réarmement OWNER. Le contrôleur vérifie pins, préflight, absence de conflit, réserve, STOP, admission existants ; le claim ne confère pas d'autorité scientifique ou runtime. Préparer preuve de refus sans copie ni modèle, de chemin indirect, de concurrence, de crash et de retour arrière. Préserver accès OWNER et capacité des autres jalons ; pas de changement de sudo, groupes, clés, connecteur ou services sans autorisation et fenêtre effectivement coordonnée. Un canal commun restreint peut demander l'unique lancement et consommer prématurément l'autorité (DoS) : ne pas confondre exclusion et identité du chat ; la désignation du titulaire reste distincte.

Autre chemin : une fenêtre strictement OWNER avec cessation effective de tous les anciens canaux privilégiés et opérations réconciliées, si prouvable. Une simple déclaration de fin, coupure DC isolée ou absence instantanée de processus ne suffit pas. Si ni séparation ni cessation effective ne sont réalisables, BLOCK limité à C2, poursuivre autres lots. Pas de modification main/ETAT, droits, infrastructure, déploiement, recette C2, activation ou coût additionnel.