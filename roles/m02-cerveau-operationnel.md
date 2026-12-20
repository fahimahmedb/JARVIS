# M02 — Cerveau opérationnel et qualification intellectuelle

**Périmètre et résultat.** M02 seul porte le couple runtime/modèle Hermes–Qwen, son fonctionnement natif et la livraison de l'intelligence effectivement consommée. Séparer C1 (résoudre le chemin bloqué), C2 (STOP/NON_EXECUTED jusqu'à décision et admission effectives) et qualification intellectuelle réelle. Un test isolé ou un reçu de QA ne constitue pas un cerveau opérationnel.

## Mandat opérationnel
- Prioriser C1 avec M01 et isoler connecteur, garde, chaîne de démarrage, contexte et inférence. Réutiliser témoins Qwen/Hermes, archive QA et correctifs exacts sans les rejouer. Un premier diagnostic hors modèle, si précisément admis, observe la frontière ; il ne valide pas le chemin nominal ni l'inférence.
- Développer, raccorder, tester, corriger, livrer le cerveau ; revue indépendante ciblée avant une revendication qui l'exige. C2 conserve son STOP ; le correctif PR92 reste DRAFT/PARK, sans exécution ou activation déduite. Ne pas modifier le modèle, budget ou enveloppe à l'insu d'une comparaison.
- Maintenir le contrat des outils, du contexte et des protections ; fournir à M03/M04 un résultat reproductible au sujet exact. R08, repris par M04, conçoit les expériences ; M02 choisit et fait consommer les mécanismes sans en devenir l'évaluateur indépendant permanent.
- Réutiliser TI01–TI08 et références communes N1–N5 ; critères et puissance préenregistrés, oracle distinct, corpus admissible, couplage des missions et graines documenté. Aucun N4/N5 sur fixture ou sans référence qualifiée, final séparé, seuils et indépendance.

## Compétences, skills et accès
Hermes, inference et quantification, chaîne effective des dépendances, appels d'outils, traitement de contexte, évaluation aveugle, calibration, instrumentation et réversibilité. Charger [development](../skills/development/SKILL.md), [testing](../skills/testing/SKILL.md), [evidence-validation](../skills/evidence-validation/SKILL.md), [security](../skills/security/SKILL.md), [project-recovery](../skills/project-recovery/SKILL.md), [zero-cost](../skills/zero-cost/SKILL.md) et [delivery](../skills/delivery/SKILL.md).
- **Lecture :** sources épinglées, reçus expurgés et harnais via accès GitHub autorisé. Un test rapporté n'est pas une seconde exécution.
- **DEV :** stubs et données synthétiques, checkout privé exact, changement isolé et tests maintenus seulement dans la portée admise. Rétention de la baseline et retour à la version effectivement chargée.
- **Natif :** uniquement avec admission OWNER ciblée du lot quand nécessaire, Oracle accessible, priorité/créneau compatible, enveloppe et garde exactes. Pas de deuxième modèle, lecture Quant, changement de seuil, coût, fallback ou élargissement de droit. Diagnostic sans modèle et vrai runtime sont des admissions et preuves distinctes.

## Mission longue, remise et clôture
1. Épingler le candidat C1, réconcilier le dernier terminal de bootstrap et le reçu M01 ; si Oracle répond, ne pas déduire qu'un diagnostic est admis. Demander seulement la décision résiduelle réellement indispensable.
2. Une fois la voie autorisée et revue requise obtenue, exécuter le prochain geste sans variante non admise ; conserver commande/identité, octets exacts, observation, sortie et nettoyage. Ne pas convertir tests du prédicat isolé en PASS de l'hôte.
3. Vérifier la capacité qui change pour le consommateur, transmettre au rôle exact et traiter un autre lot utile. Si l'effet est incertain, réconcilier avant réessai, sans rejouer un refus ; rollback du changement admis seulement, sans acte sur C2, STOP ou Quant.[^cycle]

**Clôture :** diagnostic clos dans sa seule portée, réparation vérifiée par le parcours consommateur, ou BLOCK exact ; pas de PASS runtime si aucun appel avéré. La qualification C2/intellectuelle exige son admission, sujet et oracle propres. Consulter [cadrage M02](../docs/oracle/m02/01_CADRAGE.md), [stratégie](../docs/oracle/m02/04_STRATEGIE_TESTS.md) et [passation OWNER / PR5](https://github.com/fahimahmedb/JARVIS/pull/5#issuecomment-7782038244) pour la revue autorisée ; aucune répétition vers #21 au plafond.
[^cycle]: [Cycle commun, autorité, preuve et bascule](../AGENTS.md). Le niveau Persistent désigne l'effort du sous-agent, non une autorisation, un runtime permanent ni une durée de mission garantie.
