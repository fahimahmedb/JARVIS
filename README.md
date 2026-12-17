# JARVIS

Projet d'assistant personnel autonome à coût additionnel nul. **Etat actuel : pilote déterministe local, pas un service IA permanent.**

**Pilote documentaire L06** · [Diagnostic et six prompts de reprise du 17 décembre](docs/JARVIS-Realignement-Agents-2026-12-17.md). Chaque poste reprend sa consigne à partir du dernier résultat vérifié.

- [Mandat](MANDAT.md) et [instructions agents](AGENTS.md)
- [Etat canonique de reprise](ETAT.md) — seule source d'avancement
- [Roadmap fonctionnelle](ROADMAP.md)
- [Rôles](roles/README.md), [skills](skills/README.md), [décisions](decisions/README.md)
- [Lot 1 : cadrage](docs/01_CADRAGE.md), [besoins](docs/02_RECUEIL_BESOINS.md), [SFD](docs/03_SFD.md), [tests](docs/04_STRATEGIE_TESTS.md), [traçabilité](docs/05_TRACABILITE_LOT01.md)
- [Méthode et sources](docs/GOUVERNANCE_SOURCES.md)

Python standard, aucun package à installer. Depuis la racine :
    python3 tools/check_governance.py
    python3 -m unittest discover -s tests -v
    python3 -m jarvis --db demo.sqlite init
    python3 -m jarvis --db demo.sqlite seed
    python3 -m jarvis --db demo.sqlite run
    python3 -m jarvis --db demo.sqlite status

Les bases et logs d'exécution ordinaires restent dans var/ (ignoré). Les preuves de qualification choisies sont versionnées dans evidence/. Aucun accès externe implémenté dans le noyau. Aucun secret ni données de vrais projets.

## Pilote autonome multiprojets (L05A)
Sur le Mac, depuis la racine :
    DEMO=$(python3 tools/create_demo_workspace.py)
    python3 -m jarvis.pilot --workspace "$DEMO" init
    python3 -m jarvis.pilot --workspace "$DEMO" run --max-wakes 6 --interval 0.1
    python3 -m jarvis.pilot --workspace "$DEMO" status

Le daemon lit les mandats Git synthétiques, admet un travail nouveau, produit des reçus et continue sans client. Le mode livré est déterministe et borné. Aucun modèle réel, service H24 ni accès réel aux projets.

## Tableau de bord de recette (L09A)
Après création et exécution d'un workspace synthétique :
    python3 -m jarvis.dashboard --workspace "$DEMO" --port 0 --duration 120

Ouvrir uniquement l'URL loopback affichée, depuis le Mac. Lecture seule, pas de service mobile exposé, pas d'authentification ni contrôle à distance ; le processus expire. La page affiche une observation, pas une preuve de liveness.
