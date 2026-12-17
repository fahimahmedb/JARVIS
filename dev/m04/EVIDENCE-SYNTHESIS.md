# Brief de décision à partir de pièces versionnées

Le même programme lit un dossier nouveau au lieu de choisir parmi les réponses déjà rédigées du lot 06. Il sépare exigence, test archivé et usage daté. Le dossier Atlas est fictif ; ni environnement ni service réel ne sont sollicités.

[La sortie réellement obtenue](evidence/atlas-acceptance-brief.json) montre une seule preuve d’export citée deux fois, deux résultats de reprise contradictoires, et un contrôle d’isolement qui ne vaut que pour DEV. Une observation d’usage de l’export ajoutée au pilote fait passer les points critiques non établis de quatre à trois, sans changer les autres conclusions ni prétendre que le service tourne maintenant.

Huit contrôles réussis, notamment refus d’une pièce absente/modifiée, d’une preuve datée du futur ou réattribuée à un autre critère. Ils vérifient l’intégrité et la cohérence des données reçues, pas leur auteur ni l’existence du service. Rejeu : `python3 -B -m unittest -v dev.m04.test_evidence_synthesis`. La CLI reçoit un manifeste JSON épinglé par l’appelant et ses annexes JSONL via `--exhibit E01=...`.

**Contrôle croisé M06 :** un test archivé ne peut pas devenir une preuve d’usage par renommage. Le même hash avec un autre alias, ou le même identifiant global avec un autre hash, est refusé si son classement change entre TEST et USAGE. Une preuve différente doit réellement provenir d’une observation distincte, et le composant n’authentifie pas à lui seul des métadonnées fabriquées. Les identifiants des annexes admises doivent être globalement uniques entre ces rôles.
