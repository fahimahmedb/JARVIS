# M02 — original QA remis par OWNER et contrôlé en lecture seule — 2026-12-13

Reprise main 6d2bea45ca54dc225427cef305a2fd1046db6183, ETAT a5bd526334c6a1c3fdb19546bfff6d170e356e54. Reçu de réconciliation cf9d7a8697e326f4a602a990f37cff98e8f4b240, blob c7dabece9fb2f6233d7454263fed1559d314cad6 ; ancrage indépendant 82c3d6151d2e9ed27da6bff165bddd5cf40b3262 blob bfba7f98aa7c85a09ea90d5be2a10e3e0daeba2f. OWNER a joint JARVIS-QA-M02-scratch.zip (file_000000002e8881f4b177be7f397cc494) dans le chat courant.

## Contrôles primaires réellement exécutés
Lecture des octets locaux de la pièce jointe via Python standard, sans extraction ni exécution de son code :
- ZIP 42566 octets, SHA256 7571a852cb84775908a3362a8ceb4ce0aa11493432fad2cc5c06dd3ee099af9e : concordance exacte avec le reçu historique.
- zipfile.testzip() = None ; 22 entrées distinctes ; 21 entrées manifeste, couverture exacte des fichiers hors manifeste ; 21/21 SHA256 concordants.
- SHA256SUMS f5ef8e7b6dc3add3ccc5086c9fc5bc16a61cd23211caaff4debc50025c1e8.
- capture_first_real.py 13970 octets, SHA256 af356571bfe003a0d3e3a5202c78520a3055c4b7efcfbe684d4427d6d0acf43e.
- qa_m02.py 14700 octets, SHA256 2ad4ba3dcf4ee6c3aea8e4ffc9ffb0c00c01a2ee45253390d7a5480c7d4c6bec.
- REAL_EXECUTION.md 7184 octets, SHA256 f74ec767d7d95dfc07704b6e584690c4a80158aeefec5207e5e1821d17215998.
- FROZEN.md, corpus, journaux historiques et autres fichiers concordants via manifeste exact. AST des deux scripts analysé sans import ni exécution : 16 et 36 noeuds de premier niveau, syntaxe valide. Mode opératoire lu : C2/proof conditionnel, vraie boucle native, transport HTTPX synchrone, capture indépendante et preuves détachées, slot 65536 dans contrat d'admission. Aucun assouplissement ni test rejoué.

PASS_SCOPE_M02_QA_ORIGINAL_RESTORED_AND_HASHED ; limite d'accès à l'original levée pour cette session. Pièce source conservée dans le chat (pas de promesse de visibilité dans un autre chat, aucun ZIP republié dans Git). Aucune revendication de revue indépendante nouvelle. BLOCK_REAL_M02 maintenu jusqu'à exécution réelle ; aucune exécution modèle, accès Oracle/Quant, acquisition, changement de droits ou de protections.

## Suite
Lot documentaire clos. Aucune modification de protection. BLOCK_REAL_M02 reste jusqu'à une exécution réelle. Aucun contact externe envoyé par cet agent.
