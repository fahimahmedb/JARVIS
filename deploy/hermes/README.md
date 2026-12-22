# JARVIS — staging Hermes sur Oracle
Ce répertoire prépare l'intégration native, pas un second moteur.
- `upstream-reference/` : 14 répertoires récupérés au SHA upstream et licence ; ne pas charger ni exécuter en bloc.
- `oracle_acquire.sh` : script OWNER, cible Oracle uniquement ; `source-only` ou `source-and-qwen`. Récupère source Hermes 1.0.2, uv ARM et éventuellement Qwen text-only, vérifie identité, n'installe ni n'active rien. Aucune suppression, aucun changement de timer Quant, aucune clé copiée. L'espace est contrôlé avant et entre acquisitions mais `git fetch` n'a pas de quota disque dur.
- `tools/prepare_hermes_profiles.py` (racine JARVIS) : produit hors ligne 8 profils natifs, avec provenance ; non actifs, aucun secret.

## Lanceurs Qwen historiques retirés

`oracle_qwen_gate.sh` et `oracle_qwen_repair.sh` sont retirés depuis le 15 décembre 2026. Leurs versions historiques lisaient un runtime situé dans l'espace Quant-Trade et arrêtaient puis redémarraient des unités Quant. Cela contredit la décision OWNER en vigueur : les unités Quant de l'ARM dédié restent arrêtées/désactivées et ne doivent pas être réactivées sans nouvelle décision OWNER ; les autres accès Quant restent interdits.

Les deux chemins retournent maintenant `BLOCK_LEGACY_M02_QUANT_COUPLED_RUNNER` (code 2) avant toute interaction avec l'hôte. Ce retrait ne constitue pas un nouveau lanceur, une qualification ou une admission. Le parcours Qwen dédié 8K possède son reçu historique ; le raccord réel Hermes–Qwen reste non qualifié. Tout futur lanceur devra utiliser des artefacts JARVIS-owned, l'identité et l'enveloppe isolées admises, et ne jamais lire ou modifier l'état Quant.

Le paquet de transfert se construit depuis Git exact. Installer Hermes seulement après acquisition et vérification, sous utilisateur dédié non-sudo, sans gateway (flags upstream `--commit <sha> --non-interactive --skip-browser --skip-computer-use --no-gateway-service`). Ne pas lancer l'installateur en compte ubuntu administrateur. Python 3.14 officiel requis, ne pas forcer 3.12. Exécuter le scénario BA P0 sur Oracle avant de promouvoir un modèle, puis importer les profils et activer les outils individuellement.
