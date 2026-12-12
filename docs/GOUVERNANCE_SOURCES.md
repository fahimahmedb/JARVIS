# Recherche de gouvernance — 2026-12-12
Sources publiques primaires consultées ; adoption adaptée au projet, pas certification.
- https://agents.md/ : point d'entrée portable pour instructions de travail ; AGENTS.md à la racine, pas une copie par modèle.
- https://agentskills.io/specification : dossier de skill et frontmatter name/description, chargement progressif ; skills/ est le registre canonique, adaptateurs de découverte éventuels ultérieurs.
- https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions : ADR brefs, décisions remplacées conservées ; décisions numérotées.
- https://www.nasa.gov/reference/6-2-requirements-management/ et https://www.nasa.gov/reference/system-engineering-handbook-appendix/ : liens bidirectionnels exigences, vérification et validation ; matrice BA proportionnée.
- https://csrc.nist.gov/pubs/sp/800/218/final : sécurité et provenance intégrées au cycle de développement, responsabilités explicites ; ne pas revendiquer conformité NIST.
- https://docs.github.com/en/actions/reference/security/secure-use : privilèges minimaux, actions externes épinglées au SHA intégral ; aucun workflow pour le moment.
- https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets : protection privée dépend du plan ; contrôler la capacité réelle, ne pas acheter un abonnement.
- https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners : CODEOWNERS n'est pas un contrôle d'accès indépendant.
Challenge : un document plus détaillé peut créer une seconde source de vérité ; un contrôle local est contournable par un auteur ayant les droits. Réponse : pointeurs plutôt que duplication, état unique, vérification distante séparée, limite explicite. Les règles techniques de séparation restent à prouver.
