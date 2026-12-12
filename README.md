# JARVIS

Projet d'assistant personnel autonome à coût additionnel nul. **Etat actuel : pilote déterministe local, pas un service IA permanent.**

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
