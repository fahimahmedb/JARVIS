# M06 — I7.c : preuve synthétique de protocole de recherche

**Verdict limité :** `PASS_SCOPE_M06_I7C_SYNTHETIC_RESEARCH_PROTOCOL_ONLY` · `NO_PROMOTION`  
**Branche :** `m06/i7c-synthetic-research-20261215`  
**Base :** `main` `e54cdac764c8e4beafd311bc416219ef026c3173`.

## Autorité et isolement

Le BA M06 `docs/oracle/m06/BA_L10_EXPERTISE.md` au blob `1813c4fd3fd009ad108883f30754d21f74f4b8b8` prévoit I7.c et cite une série synthétique à rupture de régime, coûts simulés, vérité connue, OOS et placebo. MANDAT, AGENTS, ETAT et ROADMAP ont été relus au HEAD de base (blobs respectifs `7e70cc8…`, `60aacdf…`, `2912ca3…`, `5acf037…`).

Lot isolé : aucune donnée, identité, permission ou service Quant réel ; aucun hôte, runtime, modèle, broker, réseau, installation, coût ou activation. ETAT n'a pas été modifié pendant l'expérience ; sa mise à jour M06 est incluse dans le commit final. PR28 M06 (F24/F29), PR90 M02 (I7.g/I7.h) et la branche `m06/procedural-transfer-evidence-20261215` (HEAD observé `e2ca958…`, revue #7738727591) sont restés intacts. Le fil M06 inaccessible demeure `UNKNOWN` ; les événements Git ne prouvent pas son arrêt.

## Préréservation et exécution

- Préréservation v1.4 publiée avant exécution : commit `8390c727ed49ece43b64d9907910f8fdb9dd0625`, fichier `PREREGISTRATION_V1_4.md` blob `5a332afe9553ac96bd8fd4d515e2520e49cfe627`.
- Source expérimentale engagée par SHA avant run : `experiment.py` `c9b073a060f1f0e9cad793fcec0eabec7fbeed903a2f4ecc89cd288749938f8d`.
- Oracle initial `8ebd20…` a timeout avant verdict. Correction de performance seulement documentée et engagée avant le second oracle : commit `922c7ed2836568e8201a652e5d5fe3464e2b37e1`, blob `4b6f39eb0499a9c972676aa3473663ed0305bb90`. Oracle corrigé SHA `3aaf41b39f159c55d157914f0af1ebbb3e0dddcda88daf466a49f628e349671d`.
- Python 3.13.5, Linux x86_64. `python3 -I -B experiment.py` exit 0 ; deux calculs internes identiques. Une seconde invocation séparée est byte-identique (terminal SHA-256 `478b830d6b6b93be08e98506d1b4d6c45a6f69ffc382e5e7682a85c5678066ba`).
- `python3 -I -B oracle_check.py` corrigé exit 0 ; 7/7 métriques indépendamment recalculées correspondent à `1e-15` (oracle SHA `1ab060c0fb485f1f06c5ea66d1198b8629b3b99c781caf72714eb53917971363`).

## Résultats v1.4 — 64 graines (2026121800–2026121863)

| Mesure | Moyenne |
|---|---:|
| Momentum net avant rupture | `+0.0014320911` |
| Momentum net après rupture | `-0.0014485916` |
| Placebo brut / net | `+0.0000439321` / `-0.0000376695` |
| IID sélectionné — développement net | `+0.0003530970` |
| IID sélectionné — holdout brut / net | `-0.0000203892` / `-0.0000915642` |
| Contrôle look-ahead invalide | `+0.0084912312` |

Le test met en évidence la rupture de régime, le biais de sélection, la fuite temporelle et l'effet des coûts dans ce DGP seulement.

## Historique RED conservé et limites

- v0 : seuil `0.00035` mal étiqueté 5SE et appliqué au net ; faux PASS reclassé RED. Script SHA `5871091e…`, terminal SHA `350e255f…`.
- v1.3 : oracle par sommation directe divergent sur une métrique de `2.3e-8`; cause exacte non isolée. Aucun résultat v1.3 n'est utilisé. Script SHA `270f2496…`, terminal SHA `a75ef38f…`, oracle SHA `459eb0d0…`, oracle terminal SHA `d8e10d44…`.
- v1.4 : premier oracle `8ebd20…` trop lent, timeout sans verdict ; correction limitée à la suppression de boucles redondantes. Le verdict final repose sur le run principal v1.4 et l'oracle corrigé.
- Archive d'exécution `final-run-v1.4.tar.gz` SHA-256 `397d30c7c44eaed79c809915ddb2ca134b458e39ad39c12ae7c6f53e8ac030ea` (sources et terminaux finaux).

Aucune compétence d'agent, gain F29, transfert réel, N4/N5, R8, expertise, rentabilité ou robustesse hors de ce DGP n'est démontré. L'oracle est une seconde implémentation du même auteur, pas une revue humaine indépendante. Revue humaine indépendante non réalisée ; pas d'adoption. Pas de merge, promotion, activation ni changement des critères canoniques.
