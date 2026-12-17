# M03 · Une demande documentaire réservée n'est pas reprise par le worker ordinaire

Le parcours qui existait avant cette extension ne réservait la tâche documentaire qu'au moment du bail. **Cette branche DEV sépare désormais l'admission du bail sans laisser la demande dans le catalogue ordinaire.** Le premier dossier admis dans un passage inscrit, dans une même transaction, le catalogue synthétique, la demande admise, puis son contrat documentaire. SQLite réutilise la table d'événements et la raison de tâche existantes. Il ne s'agit ni d'une seconde file, ni d'une autorisation à traiter un document.

```sh
python3 -S -B -m tools.m03_preclaim_dev
PYTHONPATH="$PWD/tests:$PWD" python3 -S -B -m unittest -v test_document_batch_preclaim
```

[Observation de la commande réellement exercée](terminal.json) :

1. Le contrôleur dans un processus enfant admet une demande synthétique. Le banc arrête ce processus **après** la transaction d'admission mais **avant** le callsite documentaire. Code de sortie 74 injecté volontairement.
2. Un autre processus ouvre la même base. La demande documentaire est `PENDING`, **0 tentative, 0 bail, 0 reçu**, et le worker ordinaire ne la prend pas. Ses seuls événements propres : `SUBMITTED` et `D04_FIXTURE_QUEUE_ENROLLED`. Le catalogue n'est pas un bail.
3. Un nouveau dépôt Git synthétique, distinct des projets réservés, devient admissible. Le [superviseur ordinaire](../../../jarvis/supervisor.py) le découvre, l'admet et rend son reçu de contrôle `DONE_VERIFIED`, sans modifier la demande en attente ni les projets réservés. Le [test rouge](RED.log) montre pourquoi filtrer seulement au claim n'était pas suffisant : le planificateur confondait encore le dossier en attente avec du travail ordinaire à servir.

[Store](../../../jarvis/core.py) : le chemin ordinaire ne revendique ni la demande, ni d'autres candidats du catalogue documentaire. Le [contrôleur](../../../jarvis/document_batch_fixture.py) passe un contrat épinglé (identifiants, objectif, demande, portée et présentation) au chemin d'admission. Dans la [voie documentaire](../../../jarvis/document_service.py), le même contrat est exigé sous transaction avant un bail. Il ne dispense pas de revalider l'autorité, la source, STOP, les prérequis, le budget ou la revue. Un reçu final incorpore le contrat et le catalogue dans l'ancre ; modifier l'un dans une copie ne permet pas de produire une relecture concordante.

[Contrôles](../../../tests/test_document_batch_preclaim.py) : divergence de sélection, ancien dossier non réétiqueté, deux écritures d'une même admission qui échouent ou réussissent ensemble, projet protégé exclu des admissions ordinaires, processus secondaire avant le bail, disparition d'une seule trace dans une copie, et résultat consommé par un dossier ordinaire indépendant. [344 tests ciblés](GREEN.log) sur 40 modules, dont dix sur cette protection. [80 objets contrôlés](pins.json), Python 3.12.16, SQLite 3.55.0, Git 2.56.1, Linux x86_64. Les suites précédentes ne sont pas ajoutées au total.

**Reprise volontairement non automatique.** Un état réservé sans bail est distinct d'une tentative ambiguë après effet. Une copie rouverte ne réautorise ni l'un ni l'autre. Le parcours documentaire DEV doit rester isolé et n'est pas compatible avec un ancien worker qui ignorerait les marqueurs sur la même base. Ne pas déployer sur un état ancien ni prétendre avoir prouvé une reprise native.

**Passation :** le [raccord consommable](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/RECEIPT.md), la [relecture séparée](https://github.com/fahimahmedb/JARVIS/blob/df845be1ddab82722e860edc93aa5c2174f45a64/evidence/dot/m03-archive-20261217/README.md), les [embranchements](https://github.com/fahimahmedb/JARVIS/blob/4e44df90a7c1677e8041229c675e3b838d419070/evidence/dot/m03-adaptive-20261217/README.md) et le [rapprochement M06](https://github.com/fahimahmedb/JARVIS/blob/e806c2a419729b8531a9ddd51bdd8707772fbe2e/dev/m06/CONDITIONAL_HISTORY.md) sont indépendants des preuves de qualification réelle. Pour passer au réel, il faut la bonne version du runtime, le droit de lecture limité à une vraie demande et une décision de reprise après rapprochement indépendant ; M01/M02 gardent la qualification de boucle. Aucun Oracle, élargissement de droit, activation de Dott, fusion ou C2.
