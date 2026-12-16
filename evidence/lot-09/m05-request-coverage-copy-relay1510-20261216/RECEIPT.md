# M05 — distinction entre recherches rapportées et recherches demandées (relais 15:10, 16/12/2026)

Verdict: PREPARED_SCOPE_M05_REQUEST_COVERAGE_PRESENTATION_COPY / PASS_SCOPE_STATIC_TRANSFORMATION_8_OF_8 / PARK_NATIVE_DOM_AND_SELECTION.

Base main observée: ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Contrat M05 b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d (R03/R04). Sujet exact: vue TSX 17f0ba74e647e8b2afe6842d79a1cf873f842272, test ba42e9ff78b43a5c8866006ee41455c157b3e5db, pins du candidat composé R3 c604582c2da0775ef9ae162db14d9c618f748bd8, reçu 54250740de9db62a066f5ee6af880c3fe71be4db. Lecture directe des blobs GitHub, SHA API, pas de rehash indépendant dans ce lot. Réemploi de la limite de requête de confiance revue #7773018936 et de la décision DEV #7773353915, sans rejeu.

## Delta préparé, non appliqué à un artefact partagé

Insertion unique, immédiatement après la ligne exacte de couverture annoncée:

```diff
             <p>Couverture annoncée du contrôleur : COMPLETE_VERIFIED. Projection destinée au modèle : EXCERPTS_ONLY.</p>
+            <p>Seules les recherches rapportées sont listées. La concordance avec l’ensemble des recherches demandées reste UNKNOWN.</p>
```

Motif: la couverture annoncée du contrôleur et les lignes par recherche ne prouvent pas la concordance avec la totalité des requêtes d'origine. Le texte ne déduit aucun zéro d'une requête absente, ne modifie aucun contrôle et ne réclame aucun nouveau droit. Aucun nouveau critère d'admission.

## Vérification réellement exécutée

Transformation textuelle en mémoire dans V8, vue originale 10406 caractères, test original 28528 caractères. Huit prédicats PASS: ancre unique; ajout absent du sujet; une seule ligne ajoutée et retrait restauratif identique; libellé de couverture préservé; UNKNOWN métier préservé; avertissement absence de correspondance préservé; aucun nouvel attribut/événement/lien/fetch/bouton dans l'ajout; insertion dans la synthèse rapportée avant le résultat métier. Pas de test React, DOM ou moteur natif. Aucun fichier produit changé.

Assertion proposée dans le test existant « renders the reported M04 summary, exact proof on demand and UNKNOWN on observed raw states », après l'assertion du résultat métier:

```tsx
expect(screen.getByLabelText(summaryLabel).textContent).toContain('Seules les recherches rapportées sont listées. La concordance avec l’ensemble des recherches demandées reste UNKNOWN.')
```

Assertion préparée uniquement, NON_EXECUTED. Ne pas intégrer sans sélection exacte du candidat; aucun remplacement des pins du R3 ni de PR94. Relecture native au prochain lot déjà admis, pas d'essai supplémentaire de contournement.

## Limites / suite

Ancien fil physique UNKNOWN; absence de cessation démontrée. Réconciliation read-only du dernier rapprochement PR94 #7773353915 et lot #7773392350, sans rejeu ni adoption. Quatre BLOCK M05 inchangés (chemin de build, politique navigateur, handoff renderer/fixture, admission mobile), C2 STOP/NON_EXECUTED; F21/F22 PARK. Aucun main/ETAT, code produit, PR, stage, service, runtime, permission, Oracle, Quant, projet réel, coût, STOP ni activation modifié. Prochain geste: laisser le propriétaire de l'artefact de composition consommer le delta lors de la sélection exacte si pertinent; effectuer la recette native seulement dans le chemin déjà admis. Pas de nouvelle couche ni nouvelle campagne d'audit.
