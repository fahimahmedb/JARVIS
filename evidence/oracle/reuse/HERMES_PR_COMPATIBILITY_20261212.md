# Coordinateur — compatibilité PR et admission de recette Hermes
Base main ffb62169b107e905630a0ea03611a0afe802cc24, ETAT ae83401fec70f63ccd3c1b4f50dbc6e8ea91f2c9, mandat 37469364e8facdc24522be4dfac351eefff8d8df. QA indépendante acquise a83dd2a1e46877463faa367519fec6bc36e1806c HANDOFF 9f56f8259a89add39cc790d442134993755c8400 (F02/F03 SQLite DELETE) ; ne pas rejouer. Candidat Builder 237cb03c510ee33847c6260817452dc48b95ed72, Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Périmètre réservé : reçu seul, aucun changement main/ETAT, code Builder, mandat, Oracle ou projets réels. Aucun arbitrage OWNER de compatibilité présumé.

## Lot 1 — disposition de compatibilité
Recommandation coordinateur, conditionnelle à décision OWNER : conserver fail-closed des contrats PR sans responsable. Ne jamais convertir en local-only une carte qui exige preuve PR. Ne pas supprimer tests incompatibles ni rendre le login ambiant admissible.
Sources épinglées : store original bbc56b6725c20c2f97bb88d3a879715b23d6572e, patch 02_store.patch blob 13035cccd737da5777f8850e50cc5886fb4d812d, store résultant 0bc3d7e74e5a4eebf41d877d2c047135fb1a224b ; kanban_db a2d337774b868f194f93f445f844ecc9c4b8d814 (create_task 1121–1156, assign_task 1419–1450, complete_task 2641–2677) ; PR collecteur 73ea1a5698b23233980047885f074166999b94a7 (validate_contract 23–29, _gh_env 85–121, _assignee_profile_home 124–135, collect_acceptance 138+). Tests natifs tests/hermes_cli/test_kanban_pr_acceptance.py blob a632124faf5af8c6de8a35777e790e14b7f47217.
| Cas natif | Delta attendu du candidat |
|---|---|
| test_pr_completion_requires_current_required_evidence L79–109 : create sans assignee ; success attendu True | False avant collecte ; les échecs restent non-done mais assertion de receipt/head/check après collecte devient incompatible ; fault/omission/mauvais repo restent refusés mais ne testent plus leur cause ; conserver un témoin non assigné puis répéter ces assertions sur profil fixture assigné dans recette native |
| test_acceptance_receipts_and_terminal_write_share_run_ownership L113–131 | False avant le callback race ; replacement non créé ; pour tester réellement le run, affecter profil fixture avant claim et conserver assertions de propriété/run |
| local-only L106–109, validate_contract(None) | Chemin sans gate PR inchangé, même URL dans prose ou metadata ; autres gates terminales restent applicables, local-only n'est pas preuve métier |
| test_acceptance_runs_gh_as_the_assignee_profile L137–178 ; loginless L182–219 ; ghost L336–349 | assignee non vide passe garde si revision présente ; profil non résolu ou login absent reste auth ; aucun succès présumé |
| test_gh_env_* L223–333 | Contrôles de scope, pin, tokens enterprise-only et proxy à conserver ; pas modifiés par patch store |
Geste d'admission : création avec assignee nommé ou hermes kanban assign ID PROFIL (doc apps/docs/content/en/user-guide/features/kanban.md blob d0a120fdd4ac06d1fbef723b163ca041ec8ad380 L943–958, CLI _cmd_assign dans b167ef1a0653090a3803cc22a0004f1679bd6b98 L573–578) avant claim, sans reassign forcé d'un running claimed ; conserver contrat. Vérifier profil vivant, login GitHub explicitement propre (GH_CONFIG_DIR propriété du profil ou credential scope admissible), permission effective minimale et preuve exacte HEAD/checks. Un nom seul n'est pas une identité authentifiée ; force=True ne contourne pas prepare_acceptance False, car ce retour précède le contrôle de force dans complete_task. Aucun accès réel autorisé ici.

### Exécution locale nouvelle, pas replay DELETE/réattribution
PID 2578 HEAD/branches distants vérifiés, arbre Mac propre ; PID 2787 erreur de quoting zsh avant acquisition de source ; PID 2862 blobs exacts acquis/recalculés, patch appliqué uniquement en scratch sur store ; PID 2945 erreur du harnais AST (lineno absent) avant assertions métier, corrigée par fix_missing_locations uniquement ; PID 2965 exécution réussie. Python 3.13.7, mémoire SQLite fixture, trigger minimal de fixture (PAS migration native), native prepare_acceptance original/corrigé, collect_acceptance exact avec _api simulé et subprocess.run interdit, assign_task et normalize_profile_name exacts extraits AST ; transaction, événements, résolution profil et helpers env simulés. Pas de terminal UPDATE, réattribution, migration, crash, WAL ni réseau exécutés ; pas de secret. Sandbox refus lecture MANDAT du HOME hôte et bind socket, HOME vierge. Critères avant run, script et logs conservés scratch /private/tmp/jarvis-pr-compat.WBnEt9V6. SHA256 critères efed5863752c8cd4c39bd308fe026fe167a503516263e7e17227cad4c49a06c0 ; script 0975337e65d2effb7cd3238b8e0d651a5909746df499d0206031b02a3f4b69a4 ; log a284ea96e3592cdd751d8f93f84addf4d09d948f2d05c2cf37d38981197e62e8 ; erreur loader d1b27b754c77893f3d65f376d4b2d2746cf8998bb1fcad709cfff25fb1f1ecf3. Reproduction : sources publiques au SHA exact, patch uniquement store (git apply --include=hermes_cli/kanban_pr_acceptance_store.py), script annexé, source originale conservée original/store.py ; sandbox deny network/read HOME hôte/write hors scratch, env -i HOME=scratch/home, PATH=/usr/bin:/bin, LC_ALL=C, TMPDIR=scratch, PYTHONDONTWRITEBYTECODE=1, python3 -B compat.py.
Verdict PASS_SCOPE_PR_COMPAT_SYNTHETIC ; le résultat ne démontre ni intégration native, ni authentification, ni permissions réelles. Matrice native ci-dessus = déduction statique, pytest non exécuté. Contre-exemple décisif : _gh_env(None) renvoie None (subprocess hérite ambiance) ; un profil nommé correspondant au launch home ne déclenche pas la branche routed de pin explicite (test helpers simulés, pas preuve de fuite réelle). Source native terminal_backends/local.py e342f7e489049369e64cd4637fc64ddfb55f11cd L411–445, 524–550, 636+ ; profile_env ebf89ea951fdc740e7e5d8a738734989f5c82038 L71–83. _is_routed_home est comparaison à home lanceur, non simple nom default. Tester launch/same-home ET routed, sans compte ambiant, HOME/XDG/GH_CONFIG_DIR contrôlés, aucun token/proxy/secret étranger, y compris absence de login et alias ; pas d'acceptation d'un profil nommé seul. local_env_policy afd7fff3b94df0bbffbd36c98caba0c6b6c3c48d L752–780 dépouille GH_TOKEN/GITHUB_TOKEN mais absence de pin ne garantit pas l'absence de lookup config ambiant. Garde PR non assignée nécessaire, non suffisante.

## Lot 2 — critères minimaux de non-régression native encore dus
1. Bootstrap Oracle toujours BLOCK, Qwen P0 intact ; ne pas rejouer. En environnement admis et non production, release Hermes et deux patchs exacts, quatre blobs résultants a3ecd70b12b8fc46f93a7b9c3919db25edf5db06, 54b2f59c62677a0e5f9d437bf71dfebf397147aa, beb17c90b383c626a14d59f70082821062b6c586, 0bc3d7e74e5a4eebf41d877d2c047135fb1a224b. Python/dépendances verrouillés : pm/lock.json aebdcea15058750a7eb82f92b0c16e479fe474ac Python 3.14.9+20261021, uv 0.13.5 ; uv.lock 274f123cf618acc6ca87aaa55376dfb6f7abda34 ; pyproject 8eeec941399dffb987df30cbb8ada7cd7b6cdabf L582–592 pytest 9.1.1 + dépendances dev épinglées. Vérifier import complet sans extraction AST/stubs du kernel.
2. Native tests PR originaux L79–131 gardés comme incompatibilités attendues explicites, pas un xfail global ; variante de recette assignée (pas modification Builder) avec toutes assertions de collecte, race, head, app, mauvais repo, local-only et identité. Conserver test de refus sans assigné pour les deux contrats, y compris force CLI. Exécuter suite complète native des surfaces modifiées : tests/hermes_cli/test_kanban_pr_acceptance.py a632124f..., test_kanban_decompose.py 19d12dd54d19a4cb9173aa7d0aa5cd4c03f44abe, test_kanban_decompose_db.py e82aed36402ecfbf6e4c497371d29884d5ee3636, test_kanban_db.py e5ed090c9c83b136fbe5bdcfa25ac1b053041c9d, test_kanban_db_init.py c89b7da6ede7952bb4289cd2750b2fa5eb5219ff, test_kanban_complete_live_claim_guard.py 2cff33f8f84b3bfecb5409f224affc77abccd6d8, test_kanban_review_lifecycle_complete.py 037adafc988f86fbe0722a912b3c426aa1315c20, tests/tools/test_kanban_complete_parents_tool.py 3097225e23fe529be76c1fc9b7743fd0f093d095 ; plus non-régression native complète applicable, inventaire collect-only et skips explicites. Aucun échec non expliqué, aucune réduction silencieuse des assertions. Les deux tests PR L78–131 sont marqués linux, ne pas annoncer un skip Mac comme PASS.
3. SQLite : relever depuis l'interpréteur/connexion native effective sqlite_version, sqlite_source_id(), filesystem, PRAGMA journal_mode (lecture, pas assignation), synchronous, foreign_keys, integrity_check et foreign_key_check. Native _open_configured L654–687 appelle apply_wal_with_fallback et FULL ; sqlite_support 1cac31c0b09fe91b4725c5608e950a6cc73da1d1 L139–176 et 346–420 ; tests/persistence_sqlite/core/test_sqlite_wal_reset_gate.py 8ae832ce71447b24d0632b5259d0a1d54c2cc931 : vulnerable 3.50.4, corrections 3.50.7/3.44.6 et 3.51.3+ selon gate. DELETE observé acquis QA, WAL UNKNOWN ; ne forcer ni WAL ni live downgrade d'un WAL existant, ne jamais désactiver garde. Si mode supporté DELETE reste choisi, recette native en DELETE ; si WAL effectivement choisi sur version/filesystem sûrs, recette spécifique WAL et tests requires_wal, sans présenter DELETE comme preuve WAL. Si mode non observable/unsafe, BLOCK. Vérifier colonne, 2 triggers et revisions, writers homogènes : CLI/dispatcher/workers/reviewer/dashboard même release+patch et même DB, sans ancien writer ; migration/reprise seulement en scratch autorisé. Un simple journal_mode configuré ne prouve pas le mode effectif (helper peut retourner une supposition).
4. Identité/egress : UID/GID non-sudo, HOME, chemin de profil résolu, provenance effective executable gh et config/login du responsable, accès minimal autorisé, absence de fallback ambient, sans exposer de valeurs secrètes. La fixture gh peut attester le routage, jamais les droits réels. Recette native avec fixtures locales, fail-closed si profil sans login ou non résolu et si une identité divergente peut être utilisée ; ne pas appeler GitHub réel ici. Contrôle futur d'identité distante seulement après autorisation et egress admis. Tests de stockage doivent inspecter la bonne ownership, une preuve et un run/clôture, pas une simple CI verte. QA DELETE extraite déjà passée ; objectif ici imports, chemins et mode natifs complets, non rejeu des fixtures closes.

## Lot 3 — faisabilité de la prochaine recette, contrôle indépendant de préparation
Source tests/conftest.py 4d561667a70efa1937d5a1fbed53b8c52c7d03ef L323–401 redirige HERMES_HOME et nettoie credential-shaped vars mais garde HOME stable ; ne pas lui confier seul l'isolation hôte. Pyproject L802–819 exclut integration/live par défaut ; ajouter explicitement exclusion ssh, réseau externe refusé au niveau OS, HOME/XDG/TMPDIR neufs, aucun vrai gh/credential ; le test PR github fixture L14–75 démarre ThreadingHTTPServer 127.0.0.1 et shim gh, exige loopback local (pas sandbox deny network* utilisé ici). Préparer isolation qui autorise seulement les sockets loopback requis, pas Internet, et vérifier canaris. Ne pas utiliser une CI externe, ni désactiver la garde pour obtenir un vert. PID 3015 : Python Mac 3.13.7, SQLite 3.50.4, source_id 2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3, pytest absent. Aucune installation. Verdict BLOCK_NATIVE_FULL_ENV ; suite native non exécutée, identité GitHub réelle UNKNOWN, WAL UNKNOWN. Prochain geste exact : OWNER arbitrer refus non assigné et admettre l'environnement Hermes isolé après témoin bootstrap existant ou autorisation distincte ; vérifier les quatre blobs/imports, mode effectivement choisi, puis recette PR fixture assignée et suite native sur cet environnement. Pas de mutation Oracle, d'accès projet, de collecte distante PR, Work/Codex ou autre tâche réservée. STOP limite matérielle et d'autorité ; ne pas répéter DELETE/réattribution, ni lancer un nouveau moteur.

## Trace brute du contrôle local

\`\`\`text
PASS_SANDBOX_CANARIES
PASS_LEGACY_DELTA fixture-owner/fixture-repo old=success_fixture/ambient_route new=refused/no_collection
PASS_LEGACY_DELTA https://github.com/fixture-owner/fixture-repo/pull/7 old=success_fixture/ambient_route new=refused/no_collection
PASS_LOCAL_BYPASS_UNCHANGED None
PASS_LOCAL_BYPASS_UNCHANGED ''
PASS_LOCAL_BYPASS_UNCHANGED 'local-only'
PASS_INITIAL_ASSIGNMENT qa five_fixture_requests_to_named_profile
PASS_UNRESOLVED_PROFILE_AUTH_NO_COLLECTION
PASS_ROUTED_LOGINLESS_PIN_BRANCH
OBS_SAME_HOME_NO_EXPLICIT_PIN helper_fixture_only
PASS_PROFILE_EXPLICIT_CONFIG_BRANCH
COMPATIBILITY_CHECK_EXIT=0
\`\`\`

## Harnais reproductible du seul contrôle local (archive, non code produit)

\`\`\`python
"""New compatibility comparison, not replay of QA migration/reassignment."""
from __future__ import annotations
import ast,contextlib,importlib.util,os,socket,sqlite3,sys,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
def module(name, **values):
    m=types.ModuleType(name)
    m.__dict__.update(values);sys.modules[name]=m;return m
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def extract(path,names,namespace):
    tree=ast.parse(path.read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert len(nodes)==len(names)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module="__future__",names=[ast.alias(name="annotations")],level=0)]+nodes,type_ignores=[])),str(path),"exec"),namespace)
def canary():
    try: f=open("/Users/user/JARVIS-pilot-20261212/MANDAT.md","rb")
    except PermissionError: pass
    else: f.close();raise AssertionError("home read allowed")
    with socket.socket() as s:
        try: s.bind(("127.0.0.1",0))
        except PermissionError: pass
        else: raise AssertionError("socket allowed")
    assert os.environ["HOME"]==str(ROOT/"home")
    print("PASS_SANDBOX_CANARIES")
canary()
module("hermes_cli",__path__=[])
pr=load("hermes_cli.kanban_pr_acceptance",ROOT/"src/hermes_cli/kanban_pr_acceptance.py")
@contextlib.contextmanager
def txn(c):
    c.execute("BEGIN IMMEDIATE")
    try: yield c
    except BaseException: c.rollback();raise
    else: c.commit()
module("hermes_cli.kanban_db_connect",write_txn=txn)
# Native name normalization; path resolver is deliberately a fixture.
profiles=module("hermes_cli.profiles")
extract(ROOT/"src/hermes_cli/profiles.py",{"normalize_profile_name"},profiles.__dict__)
named=str(ROOT/"home/profiles/qa")
launch=str(ROOT/"home")
def resolve(name):
    if name=="qa":return named
    if name=="default":return launch
    raise FileNotFoundError("fixture profile not found")
profiles.resolve_profile_env=resolve
assign_events=[]
ns={"write_txn":txn,"_append_event":lambda *a,**kw:assign_events.append(a[2:]),"notify_task_updated":lambda *a:None}
extract(ROOT/"src/hermes_cli/kanban_db.py",{"_canonical_assignee","assign_task"},ns)
old=load("old_store",ROOT/"original/store.py")
new=load("new_store",ROOT/"src/hermes_cli/kanban_pr_acceptance_store.py")
REPO="fixture-owner/fixture-repo"; URL="https://github.com/"+REPO+"/pull/7"; SHA="a"*40
c=sqlite3.connect(":memory:",isolation_level=None);c.row_factory=sqlite3.Row
c.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY,current_run_id INTEGER,status TEXT,completion_contract TEXT,assignee TEXT,acceptance_revision TEXT,claim_lock TEXT,consecutive_failures INTEGER,last_failure_error TEXT)")
# Test fixture, not the candidate migration: simulate revision on contract or assignee changes.
c.execute("CREATE TRIGGER revision_fixture AFTER UPDATE OF completion_contract,assignee ON tasks WHEN OLD.completion_contract IS NOT NEW.completion_contract OR OLD.assignee IS NOT NEW.assignee BEGIN UPDATE tasks SET acceptance_revision=lower(hex(randomblob(16))) WHERE id=NEW.id; END")
def reset(contract,owner=None):
    c.execute("DELETE FROM tasks")
    c.execute("INSERT INTO tasks VALUES('t',NULL,'ready',?,?, 'initial',NULL,0,NULL)",(contract,owner))
calls=[]
def api(endpoint,**kw):
    calls.append((endpoint,kw.get("profile_home")))
    if endpoint=="graphql":
        return {"data":{"repository":{"pullRequest":{"headRefOid":SHA,"baseRefName":"main","state":"OPEN","baseRef":{"branchProtectionRule":{"requiredStatusChecks":[{"context":"required","app":{"databaseId":1}}]}}}}}}
    if "/rules/branches/" in endpoint:return [[]]
    if "/check-runs" in endpoint:return [{"total_count":1,"check_runs":[{"id":42,"name":"required","head_sha":SHA,"app":{"id":1},"status":"completed","conclusion":"success"}]}]
    if "/statuses" in endpoint:return [[]]
    if "/pulls/" in endpoint:return {"head":{"sha":SHA},"base":{"ref":"main"},"state":"open"}
    raise AssertionError(endpoint)
def prepare(store,metadata):
    calls.clear()
    return store.prepare_acceptance(c,"t",None,metadata)
with patch.object(pr,"_api",side_effect=api),patch.object(pr.subprocess,"run",side_effect=AssertionError("real subprocess forbidden")):
    for contract in (REPO,URL):
        reset(contract);r=prepare(old,{"published_pr":URL})
        assert r[1]["ok"] and len(calls)==5 and all(home is None for _,home in calls)
        reset(contract);r=prepare(new,{"published_pr":URL})
        assert r is False and calls==[]
        assert c.execute("SELECT completion_contract FROM tasks").fetchone()[0]==contract
        print("PASS_LEGACY_DELTA",contract,"old=success_fixture/ambient_route new=refused/no_collection")
    for contract in (None,"","local-only"):
        for store in (old,new):
            reset(contract);r=prepare(store,{"published_pr":URL})
            assert r is None and calls==[]
        print("PASS_LOCAL_BYPASS_UNCHANGED",repr(contract))
    reset(REPO)
    assert prepare(new,{"published_pr":URL}) is False
    assert ns["assign_task"](c,"t"," QA ")
    assert c.execute("SELECT assignee FROM tasks").fetchone()[0]=="qa"
    r=prepare(new,{"published_pr":URL})
    assert r[1]["ok"] and len(calls)==5 and all(home==named for _,home in calls)
    assert r[0][3]=="qa" and r[0][2]==URL and assign_events
    print("PASS_INITIAL_ASSIGNMENT", "qa", "five_fixture_requests_to_named_profile")
    reset(REPO,"ghost");r=prepare(new,{"published_pr":URL})
    assert r[1]["classification"]=="auth" and not r[1]["ok"] and calls==[]
    print("PASS_UNRESOLVED_PROFILE_AUTH_NO_COLLECTION")
# Test exact _gh_env branches; only helpers stubbed. No actual environment/secret scope accessed.
module("agent",__path__=[])
module("terminal_backends",__path__=[])
scope={}
module("agent.secret_scope",build_profile_secret_scope=lambda _p:dict(scope))
module("terminal_backends.local",
       _is_routed_home=lambda h:h!=launch,
       hermes_subprocess_env=lambda **kw:{"HOME":launch,"XDG_CONFIG_HOME":launch+"/xdg","GH_CONFIG_DIR":launch+"/ambient-gh","GH_HOST":"fixture-enterprise"},
       served_profile_child_env=lambda *,base,**kw:dict(base))
assert pr._gh_env(None) is None
r=pr._gh_env(named);assert r["GH_CONFIG_DIR"]==named+"/gh" and "GH_HOST" not in r
print("PASS_ROUTED_LOGINLESS_PIN_BRANCH")
r=pr._gh_env(launch);assert r["GH_CONFIG_DIR"]==launch+"/ambient-gh"
print("OBS_SAME_HOME_NO_EXPLICIT_PIN", "helper_fixture_only")
scope["GH_CONFIG_DIR"]=named+"/owned-gh"
r=pr._gh_env(named);assert r["GH_CONFIG_DIR"]==named+"/owned-gh"
print("PASS_PROFILE_EXPLICIT_CONFIG_BRANCH")
c.close()
print("COMPATIBILITY_CHECK_EXIT=0")
\`\`\`
