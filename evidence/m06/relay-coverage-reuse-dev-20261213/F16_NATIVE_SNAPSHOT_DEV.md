# M06 — F16 native snapshot / revocation boundary, DEV only

Reprise OWNER, 13/12/2026. Main f58ab30710f217b11912e5251eb3dccac63ac885, PR28 parent 89a931c74595fa80680f62d237e4a4263aa32332. Delta réel sur fichiers privés synthétiques, distinct du précédent test _gate_or_stage (non rejoué). Le précédent reçu 26dc4260... distinguait le snapshot par lecture statique; ce lot exécute ses méthodes exactes. Aucune machine projet, modèle, projet réel ni configuration active.

## Identités et exécution

Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Sources intégrales lues sur GitHub puis Git blob recalculé : tools/memory_tool_store.py 026759acd4609ab2213ae89253e93a34d9b739e7 (44966 B), tools/memory_tool.py 4de9814df1449113d7344445c740febade5440f1 (26240 B). Extraits de MemoryStore 14 plages exactes inclusives dans le script, concaténés avec fin de ligne : 6587 B, blob 53345e2a7ed27097735ff9b0293eeb72eb1bbc23, calcul source et git hash-object local identiques. get_memory_dir L38-40 copié exact; constantes de rendu/format réutilisées. Classe réduite chargée par compile/exec, profile selector, host flag, scanner et mkdir doubles explicites, vrais fichiers et lecture/parse/rendu natifs. Pas full runtime ni scanner réel.

- Script [memory_snapshot_probe.py](memory_snapshot_probe.py) blob 99aadfb66ea88f1c82822776b0c4ad84fc946d4c, 5567 B, SHA256 dac222b558da747c0ef2877078b28be5d1fc6073977632ec58d2c4877c8b577a, commit 0e1be9a5d49422708ffcd9b0ae3e0e403182beef.
- Journal brut [memory_snapshot_probe.log](memory_snapshot_probe.log) blob fb1efa6d6f7ccc98a76198128bac0d41fcc82eb1, 732 B, SHA256 a2b8a1d7ddb00059d50b5af821b495ef16ffe270dbc02760da9a0f0c6e9fdb3b, commit 907a4ec40bd7692504d8b3eb827ee0b69c8df486.
- Python3.13.5 Linux x86_64 PID840, python3 -I -B memory_snapshot_probe.py, exit0 constaté. Fixtures internes nettoyées, OWN_FIXTURE_CLEANUP_TRUE. Script et journal relus sur GitHub par SHA; reconstruction reproductible en passant au script le fichier upstream memory_tool_store.py exact, vérification des deux pins (source store et extrait) avant exécution. Le script ne prétend pas avoir lu les octets du module complet dans le conteneur lors de ce run; seul extrait reconstitué localement.

## Observations 7/7

1. A : marqueur autorisé de fixture présent, B absent.
2. Deux contextes de projet simulés avec même profile path : la classe ne reçoit aucun paramètre projet et le nouveau snapshot contient A.
3. Deux profiles distincts de fixture : B présent, A absent.
4. Réécriture réelle MEMORY.md A : marqueur ancien absent sur disque, toujours dans ancien objet; snapshot neuf exclut A et voit le remplacement.
5. host_feature_enabled=false injecté : appel load_from_disk sur ancien objet ne l'efface pas; nouvel objet vide.
6. Reload autorisé met à jour le snapshot objet, pas une chaîne déjà matérialisée auparavant.
7. Flags memory_enabled=false et user_profile_enabled=false : target_enabled refuse, mais la classe réduite charge encore le snapshot. Le filtrage par appelant reste nécessaire; le système prompt complet n'a pas été testé.

PASS_SCOPE_F16_NATIVE_SNAPSHOT_EXCERPTS_REAL_FIXTURE_FILES=7/7, sept observations attendues et non sept passes de sécurité. Ni fuite réelle inter-projet, ni invalidation d'une session runtime, ni refus OS prouvés. Le scanner est un double bénin, pas une preuve d'absence d'injection. Une lecture à nouveau correcte ne rétracte pas des octets déjà servis.

## Décision de convergence

Conserver le canon Git et les gardes actuelles. Ne pas admettre un contexte contenant des données projet à partir d'une simple identité de profil, d'un flag ou de l'absence de fichier. Pour révocation/restauration, refuser la session/contexte obsolète au point d'usage via l'autorité M03/M04 existante avant nouveau rendu ou outil; reconstruire uniquement une session autorisée, vérifier fraîcheur et absence de l'ancien marqueur dans le vrai corps envoyé avant réadmission. Toute ancienne autorité reste refusée. Ne pas présumer que load_from_disk, reset mémoire ou nouveau snapshot seul vaut quiescence. Pas de nouveau registre ni patch upstream; pas de mutation mémoire active. F17 PARK tant que gain lexical insuffisant non démontré. F24 cession historique 7677598533 non attestée; M02 C2 réserve disque bloquée et M03 admission worker RED. M01 fenêtre backup libérée 7678561080 sans POST, ne prouve pas disponibilité future. Aucune réservation ARM/AMD/Mac, aucune promotion, aucun coût additionnel engagé. M05 conserve son delta gateway.

Prochain geste : intégration native autorisée avec oracle de sessions et preuve réelle M03/M04, ou consommation du terminal F24 exact. Corpus final M02/M06 séparé. Revue indépendante requise, PR28 DEV draft.
