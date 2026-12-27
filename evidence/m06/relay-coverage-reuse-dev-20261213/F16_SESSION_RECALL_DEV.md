# M06 — F16 session recall routing / scope, DEV only

13/12/2026, reprise OWNER, parent f67cfefcab6118e85018567d28c23f07f5317d77. Delta indépendant du snapshot MemoryStore et du contrôle d'écriture. Réutilisation des primitives natives et de SQLite, aucun nouvel index ni canon en production.

## Identités et exécution

Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64, tools/session_search_tool.py blob 74dd824c967b36fd4838c321fd74ec11d9ffd547, 69587 B (source complète lue et Git blob recalculé). Plages inclusives L548–568, L752–829, L967–1048 concaténées avec fins de ligne: 11450 B blob e7ec0c5283c6ca150faecc5f6b7e0769c077634e (hash calculé sur source et concordance git hash-object local). Corps exacts _search_rows, _cross_profile_reads_confined, _resolve_profile_db, _read_session, _read_scoped, _dispatch et session_search. Classe SearchSort, profil/policy, search backend, schema réduit, metadata, liens, hydration/discovery/lineage, filtres date et autres auxiliaires sont explicitement des adaptateurs. SQLite et FTS5 réels sur deux fichiers de fixture, lecteur URI mode=ro. Ni persistence_assembly native complète, ni SQL upstream, ni redaction native, ni tool registry runtime exécutés. Ne pas attribuer à Hermes la logique de filtre ou hydratation des doubles.

- [Script](session_recall_probe.py) blob 5687ded37e0f1a152d01ba2373bde23529f62531, 9534 B SHA256 d5cc47b628c28362015def04e1d33b652cba87be77b36d47f31331bca5f144ca, commit 85ec2b1e32a6c0ef04365b9c17e71f0625ffc67b.
- [Journal brut](session_recall_probe.log) blob 98588725d3372a359fe729842c8eeb02283c650a, 791 B SHA256 fc6d2c53bbbdd8442cf8c3d00429e05a37e44598116b9da33178e0f5e4dda5f9, commit 686d4e890eda159764cce78de83949944d524968. Deux blobs relus exacts.
- Linux x86_64 Python3.13.5 SQLite3.46.1 PID929, python3 -I -B session_recall_probe.py, exit0 constaté. Dix lecteurs ouverts/fermés; les deux fichiers DB ont les mêmes Git blobs avant/après les lectures. Fixtures internes supprimées. Reproduction en scratch: obtenir upstream exact, python3 -I -B session_recall_probe.py session_search_tool.py; source entière et extrait vérifiés avant chargement (le run présent utilise l'extrait reconstruit localement et rehashé, pas les octets du module complet dans le conteneur).

## Huit observations

1. _search_rows sans restriction de session transmet la requête/rôles mais pas de filtre projet ni session; lecteur FTS fixture remonte A et B du même profil.
2. Restriction session_ids=[B] transmise via adaptateur de recherche de session: B seulement.
3. Exclusion A appliquée dans adaptateur discovery: B seulement; en lecture directe A, _dispatch ignore l'exclusion et le corps _read_session retourne A. Exclusion de découverte n'est pas autorité.
4. Recherche dans A par session_id avec exclusion A: _dispatch n'envoie pas exclusion au mode search-in-session et l'adaptateur retourne A.
5. ID C seul dans profil défaut: miss sans parcours d'autre profil, un lecteur fermé.
6. Profil secondaire routé non interactif demande défaut: refus natif avant ouverture; témoin C propre accepté.
7. Racine routée et session interactive locale (flags fixture): politique native autorise l'autre profil. Comportement prévu par le docstring, pas une vulnérabilité runtime démontrée ni une permission projet.
8. Demande profile explicite: session_search remplace current_session_id par None avant dispatch (même profil dans le cas testé). Ne pas traiter current_session_id comme garde d'autorité.

PASS_SCOPE_F16_SESSION_RECALL_ROUTING_EXCERPTS_SQLITE_FIXTURE=8/8 désigne huit observations attendues; pas huit passes de sécurité. Ni fuite réelle, ni isolation multi-projet, ni effacement de données, ni toute forme de rappel natif ou registre complet qualifiés. Les ID A/B sont de fixture, aucun accès réel, aucune modification de config ou politique active.

## Décision de convergence

REUSE Git canonique et autorité M03/M04. Le rappel natif est scoped par profil ou session, pas preuve de droit projet. Exiger une admission au point d'usage avant découverte, lecture ciblée, recherche dans session, scroll et reprise; ne jamais dériver le scope d'un profil demandé, d'un ID connu, d'une exclusion de recherche ni d'un résultat FTS. Après révocation/restauration, refuser contexte/session/lecteur obsolète, revalider provenance et scope avant réinjection; une mémoire de travail effacée ne démontre pas l'effacement de l'historique. Préserver les refus inter-profils natifs. Pas de nouveau registre ni patch upstream, pas d'activation de mémoire/session_search sur données projet. Les quatre formes non intégralement exécutées restent à qualifier dans la frontière native existante après M03/M04 admission effective. F17 PARK, pas de nouveau moteur sémantique.

M01 fenêtre boot à réconcilier sur son terminal, M02 C2 réserve disque bloquée au dernier reçu, M03 worker admission non prouvée, M05 garde delta gateway F24. Cession historique F24 7677598533 toujours non attestée au dernier relevé; ne pas relancer le banc. Aucun claim ARM/AMD/Mac, accès réel, dépense supplémentaire, changement main/ETAT, ni qualification R8/F16 finale. Corpus final séparé intact. PR28 DEV draft, revue distincte.
