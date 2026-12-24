# M02/M04 — Contrats d'intelligence et métier (candidat DEV)

**Statut : DEV isolé.** Ce répertoire ne modifie aucun point d'entrée de production. Il n'active aucun fournisseur et n'envoie aucune donnée. Il ne contient pas de reçus fournisseur, informations utilisateur ou secret. Le modèle externe exact Free est une route candidate; le socle local demeure disponible. Il n'y a pas de fallback vers une route payante sans admission distincte.

## Fonctionnalités et règles
- M02 : validation JSON stricte à partir des contrats natifs existants, sans correction silencieuse ni retry. Aucun inventaire de citations ni autorité ajoutée par le modèle. Vérification authentifiée native P0 reste requise.
- M04 : calcul déterministe en centimes et ratio exact, rapprochement conservant manquants/conflits et excluant pièces non signées, règles BA datées, comparatifs de décisions. Les fixtures sont fictives; aucun ordre ni conseil personnalisé.
- Compaction : duplication exacte d'une même pièce/provenance, restitution et preuve de roundtrip; outils filtrés par autorisation du contrôleur (jamais droits modèle); effort proposé seulement hors enjeux critiques, non activé; les coûts inconnus restent inconnus. Bytes <> économie tokens.
- `SFD-target-delta.json` : 89 références d'exigences (F01–F30, Q01–05, INT, TI, B, RG, T, IA) ancrées dans leur source publique au SHA. Processus cible, données, permissions, cas d'acceptation et refus, dépendances. Les propriétaires d'autres couches restent responsables de leur intégration; preuves historiques et C2/IA seuils inchangés.
- `corpus-dev-v2.json` : 12 cas fictifs exposés et réservés au développement; aucune qualification finale. Oracles déterministes distincts de la revue de qualité humaine, aucun code généré exécuté. Cas inédits tenus par évaluateur indépendant avant tout passage final.
- Les effets sensibles, les données privées, les accès et le maintien de la disponibilité doivent rester gouvernés par les composants et contrats natifs; ce lot n'en crée pas de nouveau.

## Recette reproductible hors ligne
```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_quality test_extended
PYTHONDONTWRITEBYTECODE=1 python3 -B quality_dev_runner.py
```
Au moment de la préparation privée: 38 tests isolés passés, dont vérification d'oracle 180 lignes et 89 IDs. Test standalone utilise `p0-schema-pinned.json` (extraction statique et SHA source), qui n'est pas la preuve d'une intégration native. Toute exécution réelle exige un candidat intégré et un protocole d'admission distinct. Pas de service réseau, clé ou compte nécessaire.

## Intégration future
M03 conserve le tuple natif `(answer, usage, identity)`; appeler `quality_contracts.validate(answer, response_schema)` **avant** consommation structurée, garder le reçu brut et le schéma objet natif. Erreur → refus borné et reçu, pas de ré-envoi. Pour texte sans schema conserver exactement la chaîne; ne pas appeler validité de structure une preuve sémantique. Les références sources doivent répondre à la vérification native et ne jamais conférer de droit. Les appels outil effectués requièrent des reçus independants. Les fonctions métier sont limitées à l'oracle DEV; aucune connexion réelle. /plan et stratégie déterministe existants sont des réutilisations, non une nouvelle implémentation.

## Suite
Intégrer localement sous branche de recette avec M01/M03/M04/M06, préserver droits et états, vérifier tests de native P0, déclencher un essai apparié uniquement suite à une admission autorisée. C2 et IA d'origine restent les gates; ni N4/N5 ni SLA ni disponibilité continue démontrés.
