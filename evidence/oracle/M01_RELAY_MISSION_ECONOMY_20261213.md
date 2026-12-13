# M01 — relais OWNER : économie de mission et capacité distribuée (13/12/2026)

Base main 24c71dcd3c191f68785f18652f8184215050cb41, tree 6fde4e6a363d87b93c7a991450da34c0ef6251ba. MANDAT 35bc114d3f9a5f01dda3ac214353ab773109289d, AGENTS 00c4fa2fdc99781629b9a4ad7b0244f639c7aa35, ROADMAP 5acf037462fd33c29af5c11c6bb14769a6a65a80, ETAT 8d26e98fd9c6b80328240de7f59c47c928372050, reçu M01 b039c41eb6ff37815a7c32e382750260d7f5676b, stratégie T-CU01–09 58d7fc28d82843f6d641c1d58d37ce39df6a3318. Delta depuis 8a972371 : 4 commits M03, aucun fichier M01 modifié. Ancien fil potentiellement actif. Aucune commande Oracle/Mac, aucune recette reprise, aucun modèle, installation, droit, service ou dépense. Budget additionnel engagé 0 EUR ; facture globale UNKNOWN. Branche distincte créée après recherche vide, absence du chemin dans arbre non tronqué, permission push déclarée vraie ; comparaison branche/base identical avant écriture. Première lecture URL encodée de branche refusée HTTP400, aucune écriture à cet appel ; comparaison Git valide ensuite. Aucun ETAT ni fichier concurrent écrasé. Revue indépendante UNKNOWN ; relais non assimilable à second opérateur.

## 1 — Coût mission entière (T-CU06/08, analyse d'archive)
Source brute [native-exclusive-arm-cold-outer.log](reuse/m02-dedicated-model-20261213/native-exclusive-arm-cold-outer.log), blob 876704a4fc8f733312dc3bd224f52d2f6146b3d4, PID831712, 4B, 2 threads, Q8/65536, 9 Gio, un slot. Calcul réellement exécuté en JavaScript sur monotonic_ns M02_PHASE START/END et JSON DEV_WIRE_RESPONSE HTTP200.
- preflight START 4683773183074963 à cleanup END 4684080981093102 = 307.798018139 s.
- Copie entrées 160.697729690 s (52.20882534%), préparation 5.804852 s, exécution transitoire 125.122488484 s, préflight 0.032523921 s, cleanup 0.149950795 s, intervalles hors phases externes 15.990473249 s. Ne pas additionner phases imbriquées.
- Hermes 103.560197095 s, HTTP 67.036+17.948=84.984 s, résidu Hermes hors HTTP 18.576197095 s. Startup 9.045688872 s, pin 1.934189277 s, service 115.532 s, CPU service 189.199 s (pas CPU total outer).
- 844+83=927 tokens réellement préfill, 871 cache au second tour sur 954 ; 28+58=86 générés ; préfill 68.640511 s, génération 16.328630 s. Pas cache inter-missions ni qualification T-CU05. Résultat fonctionnel borné : lookup réel et réponse exacte, nettoyage PASS. Qualité intellectuelle, énergie, temps humain total UNKNOWN.
- Contrefactuels à coûts restants constants : copie instantanée 147.1003 s (x2.09) ; deux HTTP deux fois plus rapides 265.3060 s (x1.16). Ni benchmark A/B ni promesse. Coût copie et échec reflink déjà connus ; nouveauté : ventilation et arbitrage après ARM dédié.
Décision : priorité réemploi stock épinglé uniquement si intégrité source et isolation démontrées. Pas de nouveau cache/service, nettoyage destructif ou suppression de copie immédiate. Garder 2 threads/mmap/Q8 et réserve OS ; A/B froid/chaud et seuil T-CU04 existants.

## 2 — Contre-exemple local nouveau lecture sans copie
Test réellement exécuté dans conteneur ChatGPT Linux x86_64, Python3.13.5, 0.007533 s, fichier synthétique 4096 B, aucun modèle ni montage système. Reproduction minimale du test :
```python
import tempfile, pathlib, os, mmap, hashlib
sha=lambda x: hashlib.sha256(x).hexdigest()
with tempfile.TemporaryDirectory(prefix="m01-relay-local-") as tmp:
    p=pathlib.Path(tmp)/"stock"
    p.write_bytes(b"A"*4096); expected=sha(p.read_bytes())
    with p.open("rb") as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        assert sha(m[:])==expected
        ino=os.fstat(f.fileno()).st_ino
        with p.open("r+b") as w:
            w.write(b"B"); w.flush(); os.fsync(w.fileno())
        assert sha(m[:])!=expected and os.fstat(f.fileno()).st_ino==ino
        try: m[0]=67
        except TypeError: pass
        else: raise AssertionError("reader writable")
        q=pathlib.Path(tmp)/"replacement"
        q.write_bytes(b"C"*4096); os.replace(q,p)
        assert os.stat(p).st_ino!=ino and m[:1]==b"B" and p.read_bytes()[:1]==b"C"
assert not pathlib.Path(tmp).exists()
```
Sorties observées : PASS_COUNTEREXAMPLE_READONLY_MMAP_SEES_SAME_INODE_MUTATION ; PASS_LOCAL_READER_WRITE_REFUSED ; PASS_OPEN_DESCRIPTOR_RETAINS_OLD_INODE_AFTER_PATH_REPLACEMENT ; scratch_removed True. PASS_SCOPE_M01_LOCAL_FS_COUNTEREXAMPLES_AND_ARITHMETIC_ONLY. Pas un test de systemd BindReadOnlyPaths ou de sécurité Oracle. Hash initial, descripteur RO ou inode stable ne prouvent pas immutabilité contre écrivain source. [systemd](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec) : bind RO concerne destination. Prochaine vérification sur stock JARVIS admis : provenance, propriétaire/modes et absence de writer non autorisé (source et aliases), stabilité pendant usage, pin et isolation, refus mutation/substitution, nettoyage sans toucher stock ; sinon garder copie. Aucun changement de droits exécuté/proposé.

## 3 — AMD et Mac : réconciliation sans rejeu
Sources [ARM-AMD-DEDICATED-SSH-RECEIPT-20261213.md](reuse/m03-native-restore-20261213/ARM-AMD-DEDICATED-SSH-RECEIPT-20261213.md) blob 3cb75faec87f73729e7d3a56022f178388bca48b ; [MAC-AMD-OFFLOAD-RECEIPT-20261213.md](reuse/m03-native-restore-20261213/MAC-AMD-OFFLOAD-RECEIPT-20261213.md) blob 73822c86f10d458502576a2aa6022c2db11bdb76. PID ARM833620 : 2/2 SSH direct dédié vers AMD, wall client 1.000843 / 1.037110 s, commandes non admises refusées 2/2, trust absent refusé 2/2. PASS_SCOPE_M03_ARM_TO_AMD_RESTRICTED_SYNTHETIC_2_OF_2. Ancien BLOCK auth supersédé uniquement pour m03-compare-fixture-v1, pas shell général. AMD locaux wall 0.470027/0.493711 s, CPU enfants 0.344742/0.367982 s, RSS enfants 22573056/22663168 B. Mac 0.763106 s, CPU enfants 0.607507 s, RSS enfant 19456000 B ; résultats synthétiques identiques, pas indépendance du jugement ni gain global. Ne pas soustraire des runs différents pour déduire latence réseau exacte. Déporter lots utiles regroupés, éviter un appel distant par calcul trivial ; seuil rentabilité à mesurer en admission. ARM inférence, AMD vérifications bornées faibles en mémoire selon admission, Mac facultatif DEV, jamais dépendance H24. Pas RAM unifiée, second modèle, dispatcher ou modification clé/runner. M03 garde transport dans enveloppe réelle, claims, STOP/reprise. Dernier reçu SQLite f645bd88f11225562b9f4d2aa19def1ca7d2baff : contre-exemple DB explicite non liée au canon ; pas dispatch distant arbitraire. Aucun test de liaison rejoué.

## 4 — Challenger zéro coût, étude sans admission
Mesure M01 PID834468 déjà archivée : libre 24332636160 B, réserve 20579483648 B, overhead 544634189 B. Calcul local réellement exécuté : plafond poids supplémentaire en copie unique = 3208518323 B. Tailles affichées arrondies, mesure fraîche requise.
| Modèle | Poids estimés B | Marge une copie B | Marge deux nouvelles copies B |
|---|---:|---:|---:|
| Qwen 4B existant |3032091584|176426739|-2855664845|
| Qwen 9B IQ2_S |3480000000|-271481677|-3751481677|
| Qwen 9B Q4_K_M |6170000000|-2961481677|-9131481677|
| Granite 4.2 3B Q4_K_M IBM |2340000000|868518323|-1471481677|
Sources publiques consultées sans téléchargement : [Qwen9B](https://huggingface.co/Qwen/Qwen3.5-9B), [GGUF](https://huggingface.co/bartowski/Qwen_Qwen3.5-9B-GGUF/tree/main) IQ2_S 3.48 GB, Q4_K_M 6.17 GB ; [IBM Granite 4.2 3B](https://huggingface.co/ibm-granite/granite-4.2-3b) 25/08/2026, Apache-2.0, BFCL v4 52.41 et RULER 64K 67.52 (protocole éditeur), [GGUF IBM](https://huggingface.co/ibm-granite/granite-4.2-3b-GGUF) Q4_K_M 2.34 GB. Fiche Qwen 9B BFCL 66.1 vs 4B 50.3 ; scores fournisseurs/poids non A/B JARVIS. Granite pas démontré plus puissant ; challenger compact de tâches utiles. Pas de pin exact GGUF, coût acquisition, compatibilité b11742, rendu chat/outils ou résultat quantifié vérifiés.
Contre-exemple mémoire : IBM 40 couches attention, 8 KV heads, dim64 ; Qwen 4B 8 couches attention, 4 KV heads, dim256 + récurrent. Formule nominale KV à 65536 : 2*layers*heads*dim*65536*octets/1048576 ; blocs q8_0 34/32, q4_0 18/32, F16 2. Calcul local Qwen Q8 1088 Mio, Q4 576 Mio, F16 2048 Mio ; Granite Q8 2720 Mio, Q4 1440 Mio, F16 5120 Mio (attention seule, pas RSS ni support garanti, hors buffers/état). Poids plus petit ne garantit pas moins de RAM ou meilleure qualité. Granite double-copie ne tient pas ; acquisition directe unique non admise. PARK Qwen9B, PARK acquisition Granite, retenir ce dernier comme candidat documentaire M02 si gain potentiel justifie comparaison après C2, provenance, coût et compatibilité. Gemma E4B Q4 communautaire ~5.3 GB ([exemple](https://huggingface.co/SoAIHQ/gemma-4-E4B-it-GGUF)) ne tient pas dans cette marge. Pas changement modèle actif ni seuils INT.

## Reprise
Exploiter nouveaux reçus de charge M02 avec ventilation mission complète et contexte natif 2 tours (T-CU01/02/03/06/08). Challenger préparation sans copie seulement dans lot distinct et créneau excluant doublon ancien fil, protections identiques, preuve stabilité source. M03 garde dispatcher/transport. PARK essais Oracle/Mac et écriture partagée tant que doublon non exclu ; pas STOP OWNER inféré. Aucun objectif final déclaré atteint. Reçu de développement à réconcilier avec main, pas promotion ni remplacement de ETAT.

## Addendum — contre-épreuve sur stock réel archivé, sans nouvel accès
Main ada9e70eb0c5667ad02f05d4b445f94efd9d6c1b : deux commits M03 depuis la base, aucun M01. [Admission historique M02](reuse/COORD_M02_MODEL_REUSE_ADMISSION_20261213.md) blob e46340618db2e25b67e368178ffa9c02d94ef32f, PID812163 : poids et archive historique JARVIS UID1001, mode0600, fichier régulier à lien unique, pas de lecture jarvis-qual prouvée alors. La source est modifiable par son propriétaire selon les permissions ordinaires ; aucun mécanisme d'immuabilité n'est attesté. Même voie directe RO avait déjà été proposée et non exécutée. Le contre-exemple local ne permet pas de déclarer ces fichiers compromis, mais interdit de considérer un bind RO ou hash initial comme garantie nouvelle. BLOCK_REUSE_WITHOUT_COPY_SOURCE_STABILITY (condition technique, pas ordre OWNER) jusqu'à preuve de stabilité et admission effective ; conserver le chemin de copie existant. Ne pas rejouer le préflight ancien, modifier propriétaire/mode, monter le home, transférer des clés ou contourner une permission. Reçu M03 postérieur ne donne aucune autorité sur ce stock. Branche M01 du relais seulement, aucune mutation main.
