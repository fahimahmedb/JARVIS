# Delta M06 — conception cible et recette indépendante

Ces fichiers sont des livrables de travail du mandat JARVIS (M06, assurance multi-projets, expertise, durabilité) sur une branche dédiée. Ils ne modifient pas le runtime, les outils, les services, les secrets ou la production. Le moteur Vultr 1214 Free reste candidat uniquement. **Aucun GO de production.**

- `M06-BA-SFD-target-delta.json`: une adaptation cible par source originale; ne déduire aucun statut d'implémentation.
- `build_m06_ba_delta.py`: depuis un checkout de JARVIS contenant le commit indiqué, lit les objets de référence hors ligne et produit le delta; commande `python -B dev/m06/vultr-20261224/build_m06_ba_delta.py . /tmp/m06-ba-delta.json`. Le fichier existant est le résultat de cette commande (hors ligne). Ne pas l'utiliser comme nouveau canon : PM réconcilie les sources.
- `JOURNAL-M06.md`: preuves, limites, étapes et décisions de publication. Les preuves synthétiques personnelles et archives de qualification réelle restent privées ou expurgées; aucun identifiant de provider ni solde individuel n'est inclus.
