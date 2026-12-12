# L11A — sécurité locale ciblée
Code/tests : 3406a83cf610fec3a857f23295c0b87560f44335.
81/81 tests cumulés ; 11 tests ciblés modèle (10 existants + nouveau wall timeout), 2 nouveaux L09A, canari OS séparé PASS.
PID 71969 et contrôle 72011 : baseline 5/5 accès réussis ; sandbox-exec enfant fixe 2/2 accès autorisés réussis, 3/3 interdits refusés errno=1, aucun fichier extérieur créé. Aucun accès de vraie donnée. Profil déprécié, permissions système et metadata non exhaustives, pas appliqué au worker produit ; aucune preuve de sandbox Oracle.
Transport modèle : réponse fragmentée réellement reçue, processus enfant arrêté à échéance et parent refuse ; pas de fournisseur ni poids réel. L11B BLOCK : authentification, droits agents, egress et facturation réels, sandbox Linux, permissions et déploiement. Aucune promotion de terminal général, aucun modèle réel, aucun service permanent.
- l11-final-tests.log: SHA256 d063b2171406a8cfb7bd84ce9fd1c1b4defc66467640245182815bfc7732393e
- l11-model-focused.log: SHA256 1ec64bc3ea4519f4dfe5e8d71d604d27644b88d170c80f6ef8cb56eda419a288
- l11-os.log: SHA256 a63d8023052f2839ca8289f4a52eacf71e66de3265619c68a8d10978c559adc0
