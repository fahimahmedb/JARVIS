# M02 — contrat consommateur : unité statistique, estimand et VETO

Date : 2026-12-16. Lot documentaire DEV indépendant. 
Disposition : `DECISION_M02_C_DESCRIPTIVE_ONLY` / `PASS_SCOPE_SOURCE_CONTRACT_RECONCILIATION` / `BLOCK_INFERENTIAL_CLAIM_WITHOUT_PROVENANCE_AND_FROZEN_ESTIMAND` / `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`.

## Identité et reprise

- Base main vérifiée : `ac0f098d81e931ec647296857dd318aac7a87965`; ETAT blob `b90ba54543e43a473ffb9950f8fc3514ed8bbd03`; MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`; stratégie M02 `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`. Skills project-recovery et evidence-validation lus.
- Dernier commit M02 retourné par recherche triée : `530a2d4bd92eebc4fd7cb72f38fac3209f0e20db` (estimand CPU, décision OWNER/QA encore due). Ce lot est différent : unité et consommation de la preuve Astra.
- Proposition R08 `7f53dc2ee7259f4d3e3486951c6e7cb0fcdd8975`, blob `414005e7cdc0bca1df272be7a60373e6a054e314`; revue M06 `5152225ae022572aafdde2f2c929bf31e42c003c`, blob `39da33f0f7228b6fc75e7a80f901d2bc5dd0d2e4`; contrat R08 `e5d69639a030129280beca837977889dd651397c`, reçu `35e6b87c479cdcbb4773d87de0ea899d38e7cf52`; revue M06 famille/estimand `ec11785add706e860b52c0558cc22782072f14c0`.
- Trois fragments relus par Git blob : evidence.pyfrag `2017400e576fdba875828985c008c2f082e07ab8`, learning.pyfrag `b309c414a7574c3353586c3f979a07d4dd4b4063`, strategy.pyfrag `b87b73c18389157c0b8dd3d2f1ace903921c953e`. Les expérimentations R08/M06 et les recalculs antérieurs ne sont pas rejoués.
- Recherche des branches « independence » : deux branches R08 et deux branches M06 préexistantes, aucun contrat propriétaire M02 homonyme trouvé avant création. Activité physique de l'ancien fil M02 UNKNOWN ; aucun effet partagé, aucune prétention de quiescence. Branche M02 nouvelle, evidence-only, aucun changement des artefacts d'autrui.

## Faits et décision dans l'autorité M02

Le fragment exact compte les `origin` distincts dans discovery et holdout ; il interdit les familles discovery dans holdout mais pas deux familles identiques au sein du holdout. L'unicité des chaînes, la disjonction entre partitions et l'indépendance statistique ne sont pas équivalentes. Le code calcule `avoided` sur les lignes auxquelles la règle ne s'applique pas, `unsafe_skips` sur ces seules lignes (`not baseline or critical`), puis `tail(len(avoided), errors, 1/20)` si les flags appelants independent/frozen sont vrais et aucun critical n'est compté. Le status VETO est prioritaire dans le retour, mais le fragment historique peut encore retourner un p numérique en présence de losses sans critical. Les correctifs producteurs R08 sont distincts et non adoptés. 

**Décision M02 pour la consommation actuelle : C.** Sans provenance, plan d'échantillonnage et estimand gelé vérifiables, ne compter aucune unité comme statistiquement indépendante sur la seule foi de ses labels. Utiliser uniquement le descriptif scindé par scope, et considérer la preuve inférentielle UNKNOWN ; `conditional_p=None` dans tout résultat consommé pour cette revendication. Cette décision conservatrice n'est ni un choix OWNER d'A/B, ni une révision du seuil historique, ni un gel QA, ni une permission de lancer une campagne.

### Contrat candidat pour la prochaine admission scientifique (non gelé)

Les trois axes doivent être résolus séparément avec les surfaces existantes, sans nouvelle mémoire ni registre.

1. **Identité / dépendance.** `origin` doit correspondre au parent canonique, pas à l'identifiant d'une tentative. Une provenance de génération, de lignée, de partition et de custody doit relier le parent et la mesure. L'indépendance doit être justifiée par le design, pas déduite d'un hash, d'une cardinalité ou d'un booléen. Une famille de transfert a une identité de lignée séparée ; elle n'est pas automatiquement un cluster statistique. M03/M04 fournissent les preuves de provenance dans leur périmètre ; M02 définit les hypothèses statistiques. A (origin) est admissible seulement si l'indépendance des parents est justifiée et si l'observation par parent ou l'agrégation intra-parent est préétablie. B (cluster/family) est admissible seulement si la structure de dépendance est justifiée, les clusters indépendants et l'agrégation intra-cluster gelée. Ne pas choisir B uniquement parce que A n'est pas prouvée.
2. **Estimand.** Consigner avant observation : population cible et périmètre de transfert, contrat/candidat/baseline exacts, endpoint, unité d'échantillonnage et d'analyse, résumé et pondération, mécanisme d'inclusion/assignation, gestion des répétitions/absences/timeout/refus et de l'incertitude. Pour la revendication actuelle du fragment, l'endpoint est l'erreur de saut parmi les cas évités selon une règle figée, pas le taux d'erreur sur toutes les missions ni la valeur globale. Rapport descriptif distinct : n assignés, applied, avoided, unsafe_skips, wins, losses, missed, critical. Taux conditionnel = unsafe_skips/avoided si avoided>0 ; couverture = avoided/n si n>0. Un dénominateur nul donne UNKNOWN pour son taux, jamais zéro imputé. Pour un estimand de risque par mission, le poids d'un cluster suit la population cible déclarée et le design d'inclusion ; pour un estimand par cluster, les poids égaux ne sont légitimes que si c'est la cible déclarée. Ne substituer ni quotas observés ni poids de convenance aux poids cibles ; inclure une justification des inclusions intra-origine. Ne pas extrapoler à une strate non couverte.
3. **Inférence.** Le test binomial historique concerne des cas indépendants fixés et un modèle nul applicable. Il ne devient pas automatiquement valide pour des répétitions, une sélection issue des résultats, une agrégation cluster non binaire, ou un autre estimand. Le protocole QA indépendant doit fixer avant observation la règle, le corpus, l'hypothèse nulle, la méthode d'incertitude, les analyses/multiplicités, la cible et les seuils existants applicables. Aucune nouvelle p-value ni seuil n'est fixé ici. Toute dérive ou absence de preuve => C / UNKNOWN. L'identité familiale attestée et la disjonction discovery/holdout sont également requises pour une revendication de transfert hors famille, indépendamment de la validité statistique du taux conditionnel.

### Consommation status-first : critères d'acceptation prévus

La règle ci-dessous est une exigence de consommation M02, pas un nouveau moteur ni un patch de la source Astra. VETO, DESCRIPTIVE, BELOW_5PCT_ON_ASSUMPTIONS, NOT_ESTABLISHED sont les statuses déjà visibles dans le fragment. Les verdicts consommateurs ne sont pas des nouveaux champs du producteur.

| Cas d'entrée / preuve | Disposition consommateur attendue |
|---|---|
| status VETO, quel que soit p (y compris un p favorable) | VETO ; ne pas exploiter le p, aucune promotion |
| critical ou losses positifs, status incohérent non-VETO | VETO pour le fait critique/perte ; incohérence du reçu à résoudre, ne pas promouvoir |
| status absent/inconnu, métriques contradictoires, types ou valeurs impossibles | UNKNOWN / reçu invalide, aucun p consommable |
| status DESCRIPTIVE ou absence de provenance/estimand/gel/design admis | C : descriptif uniquement, conditional_p non consommé (None) |
| status BELOW_5PCT_ON_ASSUMPTIONS et p numérique valide, mais seulement flags appelants | C : aucune inférence |
| status NOT_ESTABLISHED avec toutes preuves | non établi pour l'endpoint exact, aucune promotion |
| status BELOW_5PCT_ON_ASSUMPTIONS avec toutes preuves, test applicable et aucune violation | résultat conditionnel candidat à revue QA, pas PASS produit ni promotion automatique |
| avoided=0 ou n absent/nul | aucun taux conditionnel, aucune inférence ; ne pas transformer absence en succès |

Contrôles structurels à exiger du futur consommateur : booléens ne sont pas des comptes ; comptes entiers non négatifs ; n positif ; 0<=applied<=n ; avoided=n-applied ; unsafe_skips<=avoided ; wins et losses <=applied (leur somme <=applied) ; missed<=avoided ; critical<=n ; p fini dans [0,1] si présent. La présence d'un p cohérent ne suffit jamais à rendre la preuve admissible. VETO explicite reste non compensable même si une autre partie du reçu est invalide. Règle de conservation : ne pas écraser le reçu brut ni modifier l'historique producteur pour afficher None au consommateur.

**Challenge matériel consommé sans rejeu :** R08 a démontré synthétiquement que 59 labels origin/family distincts peuvent partager une seule cause latente ; à risque marginal 5 %, zéro erreur a probabilité 0,95 au lieu de (0,95)^59 ≈ 0,0485. M06 a vérifié le calcul. Le contrat ci-dessus refuse l'inférence dans les deux cas de labels uniques sans preuve de design, et ne transforme pas une sélection outcome-correlated en échantillonnage valide. Ces constatations ne prouvent pas de dépendance dans des données réelles.

## Qualification et prochain geste

Exécuté dans ce lot : lecture GitHub des trois fragments exacts, reçus épinglés, vérification de la cohérence du contrat avec les statuses/compteurs source, recherche des branches et décision documentaire. Les tests de la table sont **prévus / NON_EXECUTED** : aucun consommateur complet ni oracle indépendant n'a été exécuté. Pas de PASS scientifique ; pas de revue par identité distincte. La décision C s'applique à la lecture actuelle des preuves ; le contrat prospectif doit être examiné par M06 et par un évaluateur indépendant avant adoption. Prochain geste M03/M04 : fournir la preuve de lignée et de partition existante si elle existe, sans consulter de holdout final. Si elle reste inconnue, conserver C ; M02 ne doit pas relancer une expérimentation pour remplir cette inconnue. Après preuve/admission seulement, OWNER/QA peut choisir population, estimand, unité et plan gelés ; M02 puis M06 vérifient le véritable consommateur status-first sur fixtures autorisées.

C2 STOP / NON_EXECUTED ; N4/N5 BLOCK ; intégration/adoption PARK. Aucun modèle, corpus réel ou masqué, lot refusé, runtime, Oracle, Quant, projet réel, permission, service, seuil, dépense, main, ETAT.md ou activation touché. Aucun nouveau système de mémoire, de file ou de provenance.
