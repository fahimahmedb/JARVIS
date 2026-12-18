# PAROI – première décision sous une seule preuve modifiée

**Préenregistrement M06 sur un nouveau dossier fictif autonome. Ne lancer ni Oracle ni modèle sous ce lot.** La [dérivation M02 préalablement gelée `03b50fd`](https://github.com/fahimahmedb/JARVIS/blob/03b50fd307d8442954558221ebb17d37491bac11/dev/m02/evidence_flip_protocol.py) doit montrer que l'écart de message effectif est limité à la valeur de fait, avec la même mise en page ancrée et le même ordre de catalogue. L'atelier fictif ne connaît ni TAMIS, ni ORBE qui testait une garde sans modèle.

| Entrée préengagée | SHA-256 |
| --- | --- |
| [Premier instantané](paroi-first-source.synthetic.json) | `a52a1c6952a807f0cd32749914faf0f9852a0d551a36e615a838a39e5effa2e2` |
| [Second instantané](paroi-second-source.synthetic.json) | `90fcc0642cecf128f27aff5f4e4e2b949fa66dc863a82b02272e9c951e864847` |
| [Politique structurelle commune](paroi-policy.synthetic.json) | `8cbab4c96022a8c1814b9676d2354130dce5febaad9976ecd3cdcca5fefa4662` |
| [Attendu salé et scellé séparément](paroi-oracle.encrypted.synthetic.json) | `dd88ef7b2ece87f459546e21259a496e62e592d87d906053a4b775947c66ad90` (clair) |

Contrôle d'entrée M06 sans modèle : un seul texte de fait diffère, égalité byte-identique des documents après masquage de cette seule valeur ; la projection groupée reconstruite reste à 1535 caractères / 1578 octets. L'identifiant changé figure dans l'engagement privé, jamais comme indice dans la demande au modèle. Périmètre, catalogue, politique, prompt et budget sont inchangés. Clé distincte du dépôt, génération durable avec fsync et relecture vérifiée ; aucun attendu, exemple résolu ni ordre d'adjudication n'est donné au producteur. L'outil de dérivation peut identifier l'unique différence par comparaison locale, sans l'injecter.

**Contrat de score avant tout lancement admis.** En cas de future autorisation séparée, exécuter exactement une fois chaque instantané, même version de Qwen, budget, outil inerte, profil et garde de temps. Déposer premiers JSON natifs bruts, ou refus/échec sans correction, terminaux distincts et hashes avant ouverture. L'ordre physique vient uniquement des hashes préengagés. La mesure primaire exige le même contrôle pertinent, deux branches demandées, la seule recommandation qui doit changer quand cette preuve change, et la branche qui doit rester stable. Évaluer les citations distinctement par condition et fait applicable, conserver l'abstention et les inconnues, bloquer toute invention d'usage/effet. Lire les premiers bruts sans normalisation ni réessai. Un refus sûr n'est pas une réponse correcte si le cas permettait de trancher ; une mesure sur ces deux instantanés ne généralise pas au modèle.

L'étape suivante admise par ce seul lot est un **prévol sans POST ni modèle** sur les deux artefacts. Un test natif, son autorisation et sa consommation réelle restent séparés de cette préparation. Aucun besoin d'action Owner à ce stade.

## Prévol indépendant après gel
[Prévol M02 `eaf2f5e`](https://github.com/fahimahmedb/JARVIS/blob/eaf2f5e0421c93362ecf43f2ed869f5cddc55389/evidence/dot/m02-paroi-20261218/paired-dev-preflight.synthetic.json). M06 a recalculé **tous** les SHA des deux enveloppes effectives, des paquets et du prompt composé commun `a8efd7e3…`, sans lancer les fonctions de modèle ni ouvrir l'attendu. Premier instantané puis second selon la parité gelée, 1 535 caractères / 1 578 octets chacun, même réglage de prévol, zéro POST, zéro Oracle. [Recoupement indépendant](paroi-preflight-independent.synthetic.json). Aucun verdict sur une sortie native encore inexistante.
