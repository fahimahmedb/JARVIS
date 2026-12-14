# M05 — explicitation des coordonnées annoncées (DEV)

Besoin applicable R04/R14/R15, INT07: interpréter sans confusion les preuves consultables. Consommation M04 #7711023491, revue documentaire #7711088936, guide 08a611989c465a8a80abaf47c45a3329e7096b37, PR48 au HEAD 0e9e1b966952bd414bccbcd613a642c619c51b67 non merged au relevé initial; convention attestée par le code intégré PR45. Revue indépendante M05 précédente #7710977022 (reçu 74ecbd1998747f196f7fb987b52f80aa28918297) favorable helper 67139ab9e999539966e4adc85fac31269c013f4f et test 8a29206cb1862c5daff9df72a64514b4f7e6c4b0; limite: coordonnées forgées de même longueur peuvent satisfaire la forme, UI ne vérifie pas l'authenticité du blob. Quatre méthodes reviewer non recomptées. Aucun nouveau contrôle d'autorité ni modification du helper.

Delta minimal vue ea4a70778043e430eaf63ab63c8bbc8b05cea838 (9090 B) -> 4eb30466b57e51e954a1de9c5490d0ae1ae8a36c (9579 B). Deux hunks: synthèse « lignes LF » ni occurrences ni total distinct entre recherches, détail ouvert seulement: convention LF/points de code, indices 1 et 0, intervalle UTF-8 demi-ouvert, distinction lignes visuelles et concordance au blob UNKNOWN. Texte inerte, JSON brut conservé, suffixe Consultation() strictement identique. Ce n'est pas une nouvelle règle de qualification, ni une assertion d'origine canonique, ni une preuve de compréhension OWNER.

Python3.13.5 PID1609: réemploi des extraits M04 exacts de #7711182722 (core 4aa437b78c0e96714e17b1f65ae4fcfcf0298a39, memory b2f8ac4f2da7d297b07aebc174ffc0316bc27292, bridge 455ff8859a6629ad6b717e0261917eeac5cd148e); 5/5 pins vérifiés, corpus synthétique 2 lignes LF / 3 occurrences, colonnes 7/2, CR/U+2028 conservés, oracle de slices UTF-8. Node22.16.0, vrai TSX transpilé avec TS, VM et doubles JSX/hooks, aucun React/DOM/réseau. Harnais réutilise approche 049ab9c960dfbba488ceb90a728154e61f71ed28 avec props actuelles. Première exécution RED 1/4, GREEN 2/4: espacement du collecteur de texte incorrect; correction du harnais uniquement, journaux initiaux préservés. RED final 2/4 exit1, GREEN final 4/4 exit0: synthèse, légende et JSON exact, absence de détail si refus/champs inconnus, texte inerte et cycle de vie intact. Aucun rerun M04/M06 ni nouvelle qualification.

Recette candidate native 8a29206cb1862c5daff9df72a64514b4f7e6c4b0 -> 6399f4110466adb7a1e8aca62fa2761892a0032a (17070 B, +862). Deux remplacements uniques et comparaison exacte des huit titres par JS au moment de génération; assertions de légende uniquement dans le premier test et rawHidden vérifie aussi son absence. Fichier complet nouveau non transpilé localement à ce point, Vitest/DOM/Safari NON_EXECUTED. Les huit titres inchangés n'établissent ni compilation ni exécution. Nouvelle revue distincte due pour vue/test exacts. Inventaire attendu seulement, non mesuré, 6748/81565186 B (81563835+489+862).

Archive coordinate-proof.json.gz.b64, blob 9a192fc0ee11d0847b589bbf0d6908fcd85ee052, 5984 B; gzip JSON nom->texte, mtime=0, b64 sans LF. Membres:
- make-coordinate-corpus.py 4376ef33adb233a8dd6bab293d255158d707c17d
- coordinate-producer.log c0d6bb73c24cdc8f4b503b128924d3fc024e4950
- coordinate-projection.json cc46d6d00cfbd687ece79eab7835eb9eb709cc48
- coordinate-view.test.mjs d2f41e0e83330df34773c1ac062646376406fdcd
- coordinate-initial-red.log 982873264dfa76ac6054ca422c4f0d5a084ffea8
- coordinate-initial-green.log 0a9fd7821e85d34678c1b0523402ac043f393098
- coordinate-red.log 3cd7e9e4617806950046cf62b00483d36093567a
- coordinate-green.log ed25cd33a72c41779c03b4ee67b2142962ea2dd1

Reproduction: même scratch privé que #7711182722, récupérer anciens et nouveaux pins view et core/helper exacts; décoder archive. python -I -B make-coordinate-corpus.py, NODE_PATH=$(npm root -g) M05_SUBJECT=original node --experimental-strip-types --test coordinate-view.test.mjs (exit1 attendu), puis sans M05_SUBJECT (exit0). Aucun téléchargement nécessaire si TS présent. C01/C10 PARTIAL; aucune construction R3, exécution native, admission, hôte, accès réel, droit, coût engagé, activation, merge, main/ETAT, Work/Codex/automation. Ne pas rejouer le refus #7698321540.
