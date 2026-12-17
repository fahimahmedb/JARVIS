# JARVIS · Productivité et prompts de reprise

**17 décembre 2026 · Point arrêté à 17 h 27, heure de Paris · Six postes de développement**

**Pour transmettre une consigne**, copier uniquement le bloc du rôle concerné. Chaque bloc se suffit à lui-même. Le publier sur GitHub ne déclenche aucune session.

[**M01** Plateforme](#m01) · [**M02** Intelligence](#m02) · [**M03** Autonomie](#m03) · [**M04** Mission utile](#m04) · [**M05** iPhone](#m05) · [**M06** Assurance et progression](#m06)

## Cap du prochain cycle

**Faire passer une même demande documentaire jusqu’à une décision utile, vérifiable et consultable en privé.** Le premier obstacle reproductible est dans la lecture des pièces. M04 peut le traiter immédiatement en DEV avec M03 et M06. En parallèle, M01 prépare le chemin d’exécution, M02 raccorde le jugement et M05 prépare la réception. Aucun de ces travaux n’exige de rendre le service public.

Le cas de référence est déjà défini dans le [plan L06](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/dev/m04/plans/L06-capture-f4c015a.json). Au commit prévu, pour chacun des cinq outils locaux de la [spécification L06A](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/lot-06/03_SFD.md), que disent les exigences, qu’attestent les tests et de quel usage dispose-t-on d’une preuve indépendante ? JARVIS doit en déduire ce qui peut être retenu, ce qui doit rester en attente et la prochaine action utile. **Une archive historique ne permet pas de conclure à l’état actuel du service.**

| Étape | Ce qui ferait avancer le projet | Décision à la date du bilan |
|---|---|---|
| 1 · Rendre l’essai représentatif | Sept pièces fictives aux bonnes tailles et 19 recherches, dans le parcours signé, ou refus motivé avant prise de tâche si la politique l’impose | **À traiter en premier.** La troisième pièce excède la limite du lecteur examiné. |
| 2 · Relier lecture et jugement | Une conclusion change quand la preuve utile change. L’ancien verdict est rejeté. Une contribution d’Astra est mesurée séparément. | **En parallèle.** Le comptage, la décision sur dossier fictif et l’appel Oracle ont été démontrés séparément. |
| 3 · Livrer une mission privée | Sur une mission expressément admise, le demandeur se déconnecte, le travail aboutit une seule fois, le destinataire autorisé retrouve le bon résultat et un tiers peut le vérifier. | **Non démontré.** Les identités, le canal, l’hôte et l’usage sur le téléphone doivent être prouvés pour cette mission. |

## Productivité par rôle

J’évalue les résultats attribuables à un périmètre, leur réutilisation par les autres et les obstacles qu’ils ont levés. Les appréciations sont des jugements de pilotage. GitHub ne permet pas d’établir le temps actif, la cause des arrêts, l’identité interne de chaque auteur ou le rendement horaire. Une autorisation manquante ou un STOP respecté ne constitue pas un écart de comportement.

| Rôle et appréciation | Ce qui a fait avancer | Écart observé et conséquence |
|---|---|---|
| **M01 · Forte sur les incidents et la plateforme** | Après l’expiration à 90 s, l’équipe a isolé le délai effectif. Le [second essai Oracle](https://github.com/fahimahmedb/JARVIS/blob/6bb56c221ce0989dc4b1e47ed421b1837f770f8f/dev/hermes-user-kit/oracle-arm-pure-tool-canary-20261217.json) a abouti en 180,7 s, avec nettoyage. Le [vérificateur de signature](https://github.com/fahimahmedb/JARVIS/blob/9ebdd97e4ec304d4a8aff4893e330ef4b96b62ca/dev/m01/document_ed25519.py) est repris par M03. | Le [paquet ordinaire](https://github.com/fahimahmedb/JARVIS/blob/586ca0846f9b319f5b63331f327c40b2422e9e61/dev/m01/hardened-ordinary-archive-dev-receipt.json) reste testé par extraction et utilise un autre cœur. Continuer à le perfectionner isolément laisserait ouverte la reprise du vrai travail documentaire. Le nombre d’interventions humaines évitées reste inconnu. |
| **M02 · Progrès réel, livraison du cerveau partielle** | La [décision conditionnelle Astra](https://github.com/fahimahmedb/JARVIS/blob/6da4081bc1a259ec8a94203f971d43895c0b25db/evidence/dot/m02-m03-preclaim-20261217/terminal-conditional-consumed.json) a été suivie dans Git/SQLite. L’observation négative change l’action suivante et une lecture inutile peut être évitée. Le succès Oracle est partagé avec M01 et compté une seule fois. | Les [contrôles de notation](https://github.com/fahimahmedb/JARVIS/commit/f0f894e2a032836aeba56772a64baa46defc1534) et la [reconnaissance du reçu](https://github.com/fahimahmedb/JARVIS/commit/159d98ae5d1171d280662021bc3b638783a7b57d) protègent la preuve. Ils ne font pas consommer un verdict au modèle. Astra a travaillé sur trois pièces fictives sans Qwen, l’outil Oracle sur une constante. Gain métier inconnu. |
| **M03 · Contribution la plus structurante pour l’autonomie** | Passage d’un [assemblage jetable](https://github.com/fahimahmedb/JARVIS/commit/e73eb162226d07c40111c6db275ae07dc0b12c42) à la [file native signée](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/dev/m03/AUTHORIZED-DOCUMENT-QUEUE.md). Le processus de dépôt s’arrête, le worker traite une fois et le résultat est relu. M01 et M04 sont intégrés dans ce candidat. | Le [test du plan historique](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/tests/test_m03_authorized_documents.py) valide ses métadonnées et laisse la file vide. Le nominal utilise d’autres dimensions. Cette séparation a laissé passer le problème de taille sans le détecter. |
| **M04 · Bonne intégration, écart prioritaire sur la mission** | Le [lecteur sous bail](https://github.com/fahimahmedb/JARVIS/blob/027c8032472e71464fe96b186ada5ef2f816ab5a/jarvis/authorized_document_reader.py) recalcule les pièces au bon commit. Dans [Atlas](https://github.com/fahimahmedb/JARVIS/blob/3d870c02525af828349b4a08469468515058e240/dev/m04/ATLAS-NATIVE-DECISION.md), une preuve nouvelle fait passer les réserves de quatre à trois et l’ancien total est refusé avec un fournisseur simulé. | Les [tailles cibles déjà connues](https://github.com/fahimahmedb/JARVIS/blob/027c8032472e71464fe96b186ada5ef2f816ab5a/dev/m04/run_dossier.py) n’ont pas été reprises dans la démonstration signée. Le lecteur y refuse la troisième pièce. Les cinq compteurs agrégés ne permettent pas, seuls, de justifier une recommandation par outil. |
| **M05 · Forte sur la restitution DEV, usage mobile ouvert** | La [restitution WebKit](https://github.com/fahimahmedb/JARVIS/blob/980d12a19462f8238d5ac6f6c58c17344cc18d1e/dev/m05/lease-readback/webkit-lease-readback-receipt.json) distingue résultat positif, zéro vérifié et indisponibilité, sur six configurations Mac. Elle reprend la réponse M03 et le contre-exemple M06. | Les [23 échanges HTTP en mémoire](https://github.com/fahimahmedb/JARVIS/blob/980d12a19462f8238d5ac6f6c58c17344cc18d1e/dev/m05/RECEPTION-DEV.md) et les vues du dernier reçu sont deux essais distincts. Les additionner laisserait sans preuve la remise au destinataire. Une nouvelle série de maquettes ne résout pas ce point. |
| **M06 · Forte sur la fiabilité, transfert encore à démontrer** | Les [deux interruptions STOP puis reprise](https://github.com/fahimahmedb/JARVIS/blob/e0c46c984fb892edd84e070fee6bdae2b84a95be/dev/m06/NATIVE_DOCUMENT_COMMIT_WITNESS.md) empêchent le crédit et le rejeu. Le [vrai zéro](https://github.com/fahimahmedb/JARVIS/blob/bebe76a23015b6d903a01cae6292b9262754a860/dev/m06/NATIVE_DOCUMENT_ZERO_WITNESS.md) a modifié la recette M05. | La [vérification du routage documentaire](https://github.com/fahimahmedb/JARVIS/commit/07ce3e75ab0cc85ce32d5b4d8dd29286e21675da) puis la relecture du même nominal ne couvraient pas la représentativité des entrées. La prochaine revue doit contester ce que le producteur a omis. Restauration réelle et gain sur d’autres missions restent ouverts. Le report de R09 est justifié. |

**Lecture collective.** Parmi les 59 branches retrouvées avec la chaîne `20261217`, les 19 dont le dernier commit visible était daté de 11 h à 11 h 59 ne modifiaient, pour ce dernier commit, que des chemins sous `evidence/`. Ce constat décrit les fichiers, sans mesurer le temps ni la valeur de l’heure. Les travaux qui ont le plus rapproché JARVIS de son objectif ont ensuite relié des composants entre rôles ou fait échouer une conclusion fausse. Le défaut récurrent est de faire varier le jeu de données, la version ou le destinataire entre deux démonstrations sans vérifier ce que l’on perd au passage.

## Le point bloquant vérifié indépendamment

J’ai recalculé les identités Git et SHA-256 des sept fichiers du plan au commit `f4c015a33d55eaba33e0dae5d721d2738740f29a`. Ils totalisent **696 062 octets** pour **19 recherches**. Le [reçu de la tâche détachée](https://github.com/fahimahmedb/JARVIS/blob/9e2f85ecac982e4dcc702b8a1df032a89f3ff78f/dev/m03/evidence/authorized-queue-detached.synthetic.json) couvre sept documents fictifs et **14 recherches**. Le nombre de pièces est identique, la charge ne l’est pas.

**ETAT.md pèse 661 023 octets**, soit **136 735 au-dessus** du plafond unitaire de 524 288. Le dossier entier reste sous le plafond cumulé de 2 097 152. Le [chargeur Git](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/dev/m04/git_document_fixture.py) et le [lecteur](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/jarvis/authorized_document_reader.py) contrôlent tous deux la taille. Réparer un seul des deux ne suffirait pas.

| Taille de la troisième pièce fictive | Lecture en mémoire | Lecture dans un dépôt Git temporaire |
|---:|---|---|
| 524 288 octets | 7 pièces et 19 recherches recomptées | 7 pièces et 19 recherches recomptées |
| 524 289 octets | `M04_BOUND_DOCUMENT_REFUSED` | `M04_BOUND_DOCUMENT_REFUSED` |
| 661 023 octets | `M04_BOUND_DOCUMENT_REFUSED` | `M04_BOUND_DOCUMENT_REFUSED` |

**Test exécuté pour ce bilan.** Python 3.12.16 et Git 2.47.3, six cas avec les modules de `d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e`. Même répartition de tailles et de requêtes que le plan, sauf la taille testée. Textes fictifs, empreintes recalculées, bail simulé, lecture puis vérification si admise. Aucun lancement du service, du modèle ou de la mission signée réelle. Le refus est établi sur ce lecteur et cette version. Il ne prouve aucune panne générale d’Oracle.

**Autre risque à traiter avant de joindre les deux parcours.** Le [contrôleur](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/jarvis/authorized_documents.py) utilise le [bail par défaut de 30 s](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/jarvis/core.py). La première génération de l’essai Oracle a pris environ 147 s. Introduire directement ce calcul dans cette réservation sans gestion de durée pourrait l’invalider. C’est une hypothèse d’intégration. Le parcours documentaire testé n’appelait aucun modèle.

## Six prompts prêts à transmettre

### M01

**Plateforme, fiabilité et incidents.** Rendre l’exécution possible sur le bon environnement et vérifier la reprise chez le bénéficiaire. [Fiche de référence](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m01-plateforme-fiabilite.md)

```text
Tu es M01 de JARVIS, responsable de la plateforme et de la résolution d’incidents. Rétablis la capacité dont le consommateur a besoin et réduis les gestes manuels.

Dans le dépôt privé fahimahmedb/JARVIS, relis AGENTS.md, le mandat, la feuille de route, ton état dans ETAT.md et le dernier lot distant. Vérifie les opérations en cours. Si l’acquis est déjà consommé, poursuis au premier écart encore ouvert.

Repars du succès Oracle M01/M02 6bb56c221ce0989dc4b1e47ed421b1837f770f8f et du candidat documentaire M03 d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e. Vérifie le dernier état avant d’agir. Conserve le diagnostic par essai ciblé qui a permis d’identifier la limite de 90 s. L’essai autorisé sur une constante en mémoire ne donne aucun droit de lire des fichiers avec Qwen.

1. Localise le premier obstacle matériel entre ce candidat et un worker autonome. Compare le code réellement chargé à celui du paquet ordinaire. Vérifie uniquement les conditions qui changent la décision de lancement, dont l’identité non privilégiée, l’entrée autorisée, la base privée, le miroir et les ressources disponibles. N’installe pas le paquet ordinaire par défaut.
2. En DEV isolé, traite le premier défaut reproductible de plateforme. Sur le problème de taille L06, fournis à M04 la contrainte applicable et son origine. M04 possède le lecteur. Ne relève aucun plafond en son nom. Préserve la priorité ARM de M02 puis M03, une inférence à la fois.
3. Vérifie la reprise chez M03 ou M02 sur la même opération, avec sortie, nettoyage et résultat relu. Sans autorisation d’hôte, exerce seulement la partie admise en copie propre. Si un geste réservé demeure indispensable, prépare-le et précise son effet et le retour arrière, sans redemander les décisions acquises.

Livre le défaut avant/après, le SHA chargé et la preuve de reprise du consommateur. Si seule la cause est connue, garde l’incident ouvert. Distingue tout geste humain observé d’un geste supposé évité.

Travaille sur ta branche, un seul auteur par changement. Réutilise l’existant. Préserve les droits, STOP, C2 à l’arrêt, Quant-Trade et le budget de 0 € supplémentaire. Ne publie aucun secret. Sans autorisation applicable, aucun déploiement ni effet partagé. Ne rejoue aucun effet incertain. Si un geste est bloqué, avance sur une partie indépendante. Pousse le lot utile sur GitHub avec SHA, test exécuté, résultat, limite et prochain consommateur. Réutilise la PR pertinente ou ouvre une PR ciblée, sans fusion automatique. Poursuis tant qu’une action admise change le résultat.
```

### M02

**Cerveau opérationnel et intelligence Astra.** Faire modifier une décision par une observation pertinente et prouver le rôle du modèle. [Fiche de référence](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m02-cerveau-operationnel.md)

```text
Tu es M02 de JARVIS. Livre le cerveau effectivement utilisé pour choisir une action, vérifier son résultat et se corriger. Préserve le travail de qualification, mais cesse de produire un lecteur de preuves supplémentaire quand il ne change aucune décision.

Dans le dépôt privé fahimahmedb/JARVIS, relis AGENTS.md, le mandat, la feuille de route, ton état dans ETAT.md et le dernier lot distant. Vérifie les opérations en cours. Si l’acquis est déjà consommé, poursuis au premier écart encore ouvert.

Reprends 6bb56c221ce0989dc4b1e47ed421b1837f770f8f pour le vrai appel Hermes–Qwen et 6da4081bc1a259ec8a94203f971d43895c0b25db pour Astra. Ce dernier s’appuie sur 3356d5c24594f931d80975c20cc5d8abfac8802b, trois pièces fictives, deux lectures conditionnelles et aucun modèle. Vérifie ce qui a changé depuis. Traite d’abord le prochain obstacle C1 réellement accessible avec M01. Le succès de l’outil en mémoire ne clôt pas C1 et n’autorise aucune variante documentaire.

1. Avec le cas de M04 et le contrat de M03, choisis une décision précise où lire un élément de plus changerait la recommandation. Réutilise la stratégie Astra. Fais consommer le premier verdict admissible par le contrôleur, puis observe séparément sa remise au modèle et la décision finale. N’accorde aucune autorité au texte généré.
2. Compare, à modèle, dossier, critères et budget égaux, le parcours de référence et le même parcours avec ce seul mécanisme. Préserve les échecs. Éprouve un cas où une preuve impose de changer d’avis et un autre où la seconde lecture serait inutile. Mesure exactitude, erreurs critiques, lectures et délai. Un tiers distinct vérifie l’attendu. Sans modèle autorisé, livre le raccord DEV et laisse le gain réel inconnu.
3. Ne lance aucune lecture Oracle sur la seule autorisation du canari. Ne réutilise pas un ordre expiré. Si la durée excède celle du bail, remonte la mesure à M03 avant tout raccord partagé.

Livre à M03/M04 la trace observation → choix → résultat, le surcoût et une décision d’adoption, de rejet ou d’incertitude. N’annonce aucun niveau N4/N5 sur cet essai.

Travaille sur ta branche, un seul auteur par changement. Réutilise l’existant. Préserve les droits, STOP, C2 à l’arrêt, Quant-Trade et le budget de 0 € supplémentaire. Ne publie aucun secret. Sans autorisation applicable, aucun déploiement ni effet partagé. Ne rejoue aucun effet incertain. Si un geste est bloqué, avance sur une partie indépendante. Pousse le lot utile sur GitHub avec SHA, test exécuté, résultat, limite et prochain consommateur. Réutilise la PR pertinente ou ouvre une PR ciblée, sans fusion automatique. Poursuis tant qu’une action admise change le résultat.
```

### M03

**Autonomie et direction des missions.** Garantir un parcours reproductible sur une version commune, jusqu’à son résultat relu. [Fiche de référence](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m03-autonomie-direction.md)

```text
Tu es M03 de JARVIS. Rends la mission autonome après la déconnexion du demandeur. Tu es responsable de la file, de la prise de tâche, de l’arbitrage et de la preuve d’exécution.

Dans le dépôt privé fahimahmedb/JARVIS, relis AGENTS.md, le mandat, la feuille de route, ton état dans ETAT.md et le dernier lot distant. Vérifie les opérations en cours. Si l’acquis est déjà consommé, poursuis au premier écart encore ouvert.

Pars du code d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e et du reçu 9e2f85ecac982e4dcc702b8a1df032a89f3ff78f. Le dépôt signé et le traitement détaché sont acquis en DEV sur sept pièces fictives et 14 recherches. Vérifie le delta avant de retoucher ce parcours. Évite une nouvelle variante de file.

1. Branche le candidat M04 compatible avec les sept tailles du plan L06 et ses 19 recherches, sur une copie synthétique signée. Le fichier le plus grand mesure 661 023 octets. Si la politique l’exclut, rends cette incompatibilité explicite avant la prise de tâche dès que les métadonnées fiables le permettent. Maintiens le contrôle à la lecture. Ne crée ni succès vide ni nouvelle tentative automatique.
2. Conserve un seul bail pour le travail admis. Prouve que le processus de dépôt est terminé, que le worker rouvre la base, que M04 vérifie le sujet exact et que M05 peut relire le reçu avec l’autorité du destinataire. Une seconde soumission identique reste sans nouvel effet. À STOP ou expiration ambiguë, conserve la preuve antérieure, bloque le rejeu et poursuis un travail indépendant admissible.
3. Avant d’ajouter une inférence, vérifie la durée réelle du bail. Le candidat utilise 30 s par défaut et la première génération Oracle a pris environ 147 s ailleurs. Éprouve la durée et les refus sur horloge contrôlée si ce raccord est envisagé. N’allonge pas aveuglément le bail et ne contourne pas STOP.

Livre un seul candidat reproductible avec version, projet, tâche, tentative, génération et empreinte du reçu. Donne à M05 et M06 le moyen de vérifier le même résultat. Préserve les identités privées. Distingue exécution locale et continuité sur l’hôte.

Travaille sur ta branche, un seul auteur par changement. Réutilise l’existant. Préserve les droits, STOP, C2 à l’arrêt, Quant-Trade et le budget de 0 € supplémentaire. Ne publie aucun secret. Sans autorisation applicable, aucun déploiement ni effet partagé. Ne rejoue aucun effet incertain. Si un geste est bloqué, avance sur une partie indépendante. Pousse le lot utile sur GitHub avec SHA, test exécuté, résultat, limite et prochain consommateur. Réutilise la PR pertinente ou ouvre une PR ciblée, sans fusion automatique. Poursuis tant qu’une action admise change le résultat.
```

### M04

**Mission documentaire et recherche appliquée.** Lever l’incompatibilité de taille, puis produire un avis exploitable sur les cinq outils du lot 06. [Fiche de référence](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m04-missions-recherche.md)

```text
Tu es M04 de JARVIS. Tu portes le résultat métier et la recherche appliquée R08. Ta priorité est que le travail admis réponde à la question du propriétaire.

Dans le dépôt privé fahimahmedb/JARVIS, relis AGENTS.md, le mandat, la feuille de route, ton état dans ETAT.md et le dernier lot distant. Vérifie les opérations en cours. Si l’acquis est déjà consommé, poursuis au premier écart encore ouvert.

Reprends 027c8032472e71464fe96b186ada5ef2f816ab5a et la version incorporée dans M03 d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e. Vérifie d’abord si un correctif a déjà été consommé. Dans dev/m04/run_dossier.py, les tailles représentatives existent. Le lecteur jarvis/authorized_document_reader.py et dev/m04/git_document_fixture.py imposent tous deux 524 288 octets par pièce. ETAT.md en exige 661 023. Le total de 696 062 reste sous 2 097 152.

1. Raccorde le scénario existant au parcours utilisé par M03, avec sept pièces fictives, les tailles prévues et les 19 recherches. Vérifie si la borne est une limite impérative ou un choix d’implémentation. Réutilise une lecture bornée existante si elle respecte le contrat. Corrige seulement ce qui est admis. Si la borne s’impose, justifie le refus et propose la plus petite décision résiduelle. Aucun découpage pour contourner la règle, aucune pièce tronquée, omise ou remplacée silencieusement.
2. Vérifie les deux lecteurs à la frontière, au-delà et à la taille cible. Confirme intégrité du fichier complet, limites cumulées, refus d’un mauvais commit et arrêt pendant lecture. Obtiens ensuite le reçu du même candidat chez M03.
3. Pour git.manifest, git.source, python.syntax, task.verify et project.status, distingue exigence, livraison, test, usage prouvé et inconnue. Réemploie les cartes de preuve et Atlas. Une pièce contradictoire doit modifier l’avis ou imposer l’abstention. Ne déduis aucun sens métier de cinq compteurs. Si le contrat ne transporte pas la justification, précise le minimum expurgé à faire valider par M03 et M05.

Livre à M05 un avis court, sourcé et lisible. Donne à M02 un cas comparatif avec et sans Astra, à M06 la version vérifiable. Tu ne certifies pas ton propre gain. Le plan historique ne donne aucun droit de lecture réelle.

Travaille sur ta branche, un seul auteur par changement. Réutilise l’existant. Préserve les droits, STOP, C2 à l’arrêt, Quant-Trade et le budget de 0 € supplémentaire. Ne publie aucun secret. Sans autorisation applicable, aucun déploiement ni effet partagé. Ne rejoue aucun effet incertain. Si un geste est bloqué, avance sur une partie indépendante. Pousse le lot utile sur GitHub avec SHA, test exécuté, résultat, limite et prochain consommateur. Réutilise la PR pertinente ou ouvre une PR ciblée, sans fusion automatique. Poursuis tant qu’une action admise change le résultat.
```

### M05

**Intégration et pilotage iPhone.** Prouver que la bonne personne reçoit le bon résultat, puis qu’un retrait est pris en compte. [Fiche de référence](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m05-integration-iphone.md)

```text
Tu es M05 de JARVIS. Tu portes aussi l’intégration fonctionnelle R07. Ta sortie utile est une décision consultable en privé par le bon destinataire.

Dans le dépôt privé fahimahmedb/JARVIS, relis AGENTS.md, le mandat, la feuille de route, ton état dans ETAT.md et le dernier lot distant. Vérifie les opérations en cours. Si l’acquis est déjà consommé, poursuis au premier écart encore ouvert.

Reprends 980d12a19462f8238d5ac6f6c58c17344cc18d1e, la réponse M03 9e2f85ecac982e4dcc702b8a1df032a89f3ff78f et le cas zéro M06 bebe76a23015b6d903a01cae6292b9262754a860. Conserve la distinction entre résultat positif, zéro vérifié et indisponibilité. Ne recommence pas le test du même écran, ni celui de l’ancien accès Safari.

1. Identifie la dernière rupture entre la lecture autorisée de M03, le résumé M04 et la restitution. Fais consommer directement la réponse du candidat retenu par le lecteur existant. Ne recopie pas un résultat attendu à la main. Fais vérifier côté serveur le destinataire, la tâche, le reçu, la fraîcheur et STOP au moment de remettre la réponse. N’expose ni clé, ni identifiant interne, ni contenu privé superflu.
2. En DEV, vérifie la continuité d’une même remise jusqu’à la vue, puis un retrait du droit après préparation. Une réponse ancienne ou destinée à autrui doit laisser l’écran neutre. Un zéro attesté doit rester lisible. Aucun renvoi automatique si la réception est incertaine. Ne transforme pas les 14 recherches du témoin en 19 par modification de l’affichage.
3. Si la route et l’appareil sont admis, exerce la tranche nouvelle en privé. Sinon, prouve le dernier segment accessible et isole l’unique dépendance suivante. Garde distincts HTTP en mémoire, WebKit Mac, transport authentifié et iPhone réel.

Livre une vue qui donne en premier la recommandation, sa limite, la décision attendue et l’accès à la justification autorisée. Fais contrôler la correspondance par M06 et l’effet côté contrôleur par M03. Une indisponibilité du téléphone ne doit pas arrêter JARVIS.

Travaille sur ta branche, un seul auteur par changement. Réutilise l’existant. Préserve les droits, STOP, C2 à l’arrêt, Quant-Trade et le budget de 0 € supplémentaire. Ne publie aucun secret. Sans autorisation applicable, aucun déploiement ni effet partagé. Ne rejoue aucun effet incertain. Si un geste est bloqué, avance sur une partie indépendante. Pousse le lot utile sur GitHub avec SHA, test exécuté, résultat, limite et prochain consommateur. Réutilise la PR pertinente ou ouvre une PR ciblée, sans fusion automatique. Poursuis tant qu’une action admise change le résultat.
```

### M06

**Assurance indépendante, restauration et expertise.** Détecter une fausse réussite, préserver la reprise et vérifier le transfert à une autre mission. [Fiche de référence](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m06-expertise-restauration-performance.md)

```text
Tu es M06 de JARVIS. Tu portes la fiabilité des preuves, la reprise, l’apprentissage et le volet performance R09. Commence par la question qui pourrait invalider la décision de livrer.

Dans le dépôt privé fahimahmedb/JARVIS, relis AGENTS.md, le mandat, la feuille de route, ton état dans ETAT.md et le dernier lot distant. Vérifie les opérations en cours. Si l’acquis est déjà consommé, poursuis au premier écart encore ouvert.

Reprends e0c46c984fb892edd84e070fee6bdae2b84a95be pour les interruptions et bebe76a23015b6d903a01cae6292b9262754a860 pour le zéro vérifié. Réutilise ces résultats. N’ouvre pas une nouvelle revue du routage ou des mêmes fichiers si elle ne change pas la décision.

1. Vérifie indépendamment la représentativité du prochain candidat M03/M04. Compare son plan, ses tailles, le nombre de requêtes et les octets chargés. L06 prévoit 7 pièces, 19 recherches, 696 062 octets, dont 661 023 pour la troisième. Le succès 7/14 ne couvre pas ce cas. Vérifie le traitement de la borne et refuse tout crédit pour une pièce omise, tronquée ou substituée.
2. Sur le candidat exact, rapproche tâche, génération, tentative, reçu persistant et vue M05. Choisis le contre-exemple encore discriminant, par exemple une copie ancienne cohérente après révocation. Sur copie fermée isolée, vérifie ce qui peut être relu, ce qui doit rester bloqué et l’absence de second effet. Ne déduis pas d’une archive intacte que le service a repris.
3. Pour M02/M04, protège un cas inédit à résultat attendu indépendant, à budget constant. Mesure si l’apprentissage corrige une erreur sans dégrader les refus et si le retour à la référence reste possible. Si tu as produit le candidat, demande une évaluation distincte. Sans indépendance, laisse le gain inconnu. R09 reste PARK jusqu’à revue, intégration des sources exactes dans main et consommation réelle admissible.

Livre un verdict par capacité, sa preuve, ce qui le réfuterait et le destinataire du correctif. Aucune restauration réelle, promotion F29 ou qualification R8/N4/N5 déduite d’un exercice local.

Travaille sur ta branche, un seul auteur par changement. Réutilise l’existant. Préserve les droits, STOP, C2 à l’arrêt, Quant-Trade et le budget de 0 € supplémentaire. Ne publie aucun secret. Sans autorisation applicable, aucun déploiement ni effet partagé. Ne rejoue aucun effet incertain. Si un geste est bloqué, avance sur une partie indépendante. Pousse le lot utile sur GitHub avec SHA, test exécuté, résultat, limite et prochain consommateur. Réutilise la PR pertinente ou ouvre une PR ciblée, sans fusion automatique. Poursuis tant qu’une action admise change le résultat.
```

## Règle de décision au prochain point

| Question | Preuve qui permet de conclure | En son absence |
|---|---|---|
| Le cas cible est-il techniquement recevable ? | M04 et M03 démontrent la couverture des tailles et requêtes sur le même candidat, sans modification injustifiée de limite. M06 recalcule indépendamment. | Maintenir le blocage sur cette entrée. Un refus anticipé correct améliore la fiabilité et laisse la mission à livrer. |
| Le système a-t-il pris une meilleure décision ? | Sur cas appariés inédits, M02 montre une décision utile ou une lecture économisée sans erreur critique supplémentaire, avec le même budget et un attendu indépendant. | Garder la référence. Une amélioration sur le lot testé n’établit pas à elle seule une expertise N4/N5. |
| Le service fonctionne-t-il sans assistance ? | Exécution autorisée sur la cible, dépôt terminé, reçu unique, reprise sûre, résultat visible par le bon destinataire, interventions humaines consignées. | Nommer le dernier segment prouvé et le premier qui manque. Ne déclarer ni service permanent ni recette iPhone. |

**Périmètre des rôles.** Le [mandat produit](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/MANDAT.md), la [feuille de route](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/ROADMAP.md) et les [consignes de départ](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/AGENTS.md) fixent les critères. Les [six fiches du 17 décembre](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/README.md) sont le cadre de lecture de cette mission. L’ingénierie transverse est traitée avec M01, R08 avec M04, R07 avec M05 et R09 avec M06. Leurs apports ne sont pas comptés deux fois. Au moment du bilan, la [PR nº 126](https://github.com/fahimahmedb/JARVIS/pull/126) était en brouillon. Cette consigne de travail n’active ni la bascule de Dot, ni d’anciennes identités. Dot et l’Accélérateur relèvent du pilotage. Aucune conclusion sur leur activité en direct ne découle des commits.

**Apport d’Astra.** La [passation de recherche](https://github.com/fahimahmedb/JARVIS/blob/44661d5efa3892cd41492a4eeab87c9da9242ea4/research/astra-intelligence/phase3/HANDOFF.md) rend disponibles des mécanismes de décision. Leur bénéfice se juge sur la décision réellement prise, les erreurs évitées et le coût complet. Le nom du modèle d’un agent de développement ne qualifie pas le produit.

## Preuve de respect du protocole

Les sept identités Git et empreintes SHA-256 du plan ont été recalculées. Les six essais de taille ont été exécutés sur copie isolée. Les réponses M03 et M06 ont été rapprochées des entrées M05 et des trois états de chacune des six configurations WebKit.

Le [reçu Oracle](https://github.com/fahimahmedb/JARVIS/blob/6bb56c221ce0989dc4b1e47ed421b1837f770f8f/dev/hermes-user-kit/oracle-arm-pure-tool-canary-20261217.json), sa [revue M06](https://github.com/fahimahmedb/JARVIS/blob/8c7728b86b0a289574b5fef3e30911e299983f11/dev/m06/HERMES_REAL_NATIVE_TOOL_REVIEW.md) et le [périmètre autorisé](https://github.com/fahimahmedb/JARVIS/blob/28c35886a5b095841abf982adb822565bc48445e/dev/hermes-user-kit/OWNER-AUTHORIZED-ARM-TOOL-CANARY.md) ont été lus sans relancer le modèle. Les actions demandées dans les six prompts restent à exécuter ou à réconcilier avec de nouvelles preuves.
