# M01 · Connexion retrouvée ou travail repris ?

**Livrable DEV utilisable hors ligne : [lecteur autonome](./relecture.html)**. Télécharger le fichier seul et l’ouvrir localement avec JavaScript. Le curseur rejoue les observations ; les deux cartes distinguent accès et résultat de la tâche. Aucune installation, connexion, commande sur une machine ou donnée personnelle n’est nécessaire. Le code n’utilise ni stockage du navigateur ni réseau. Ce n’est pas un écran de suivi en direct.

**Cas concret.** Deux connexions peuvent afficher le même nom. Dans la reconstitution du 17 décembre, le premier voyant « prêt » appartient à une autre connexion. Le lecteur l’écarte. Le second atteste uniquement d’un signal ; la lecture ultérieure ne fournit toujours pas de résultat du consommateur. Le lecteur ne ferme donc pas l’incident.

| Étape du scénario | Accès retenu | Travail repris ? |
| --- | --- | --- |
| 2 · annonce d’une autre connexion | non établi | non démontré |
| 4 · annonce sur la paire attendue | signal seul | non démontré |
| 5 · lecture constatée | lecture seulement | non démontré |

Une règle témoin « au moins un READY ⇒ reprise » donnerait **trois faux positifs** sur ces trois coupes. Ce témoin n’est pas attribué au code de `main`.

## Origine et portée

- [Mandat M01 consolidé, PR 126 en brouillon](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m01-plateforme-fiabilite.md) ; [procédure d’incident](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/skills/incident-response/SKILL.md) et [recette transverse](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/transverse/QUALIFICATION.md). Base du lot : `f4c015a33d55eaba33e0dae5d721d2738740f29a`.
- Exemple « Reçus » : deux observations historiques transcrites manuellement depuis les reçus privés. Le [16 décembre à 16:01:37 UTC](https://github.com/fahimahmedb/JARVIS/blob/c40178fcf47db9aa1344ee78046975927d12654a/evidence/m01/oracle-online-readonly-reconciliation-20261216-160120Z/RECEIPT.md#L18), une lecture a été constatée. Le [17 décembre à 10:27 UTC](https://github.com/fahimahmedb/JARVIS/blob/94b8e4b7e14d95827c3311d04ca4be71e946d676/evidence/dot/m01-oracle-readiness-20261217/RECEIPT.md#L3), l’annuaire a signalé le connecteur hors ligne. Les deux extraits ne prouvent pas la continuité d’identité et de session. Ils sont donc classés par libellé, **sans déduire une panne de la machine** ni inventer de seconde pour le relevé à la minute.
- « Deux connexions » est un scénario anonymisé inspiré de l’incident, pas une capture primaire. Les trois autres exemples sont fictifs. Aucun journal brut, nom de machine, compte, chemin privé ou identifiant d’appareil n’est nécessaire. L’outil ne lit pas les historiques automatiquement : il reçoit uniquement des événements déjà réduits.
- Ce travail ne tente aucune action sur l’infrastructure. Aucune qualification de la boucle, démonstration de service restauré, intervention OWNER évitée ou mesure du temps humain ne découle de ces essais. **Q18 non démontré.** Aucun geste OWNER pour utiliser cette preuve en DEV.

## Réemploi

Dans « Ma trace anonymisée », utiliser une seule chronologie par incident. Le volet **Format et limites** décrit les codes. L’en-tête déclare la connexion D, le profil P et la tâche O attendus. S augmente à chaque reconnexion. Ne jamais identifier D ou P par un nom d’affichage seul, ni renuméroter une ancienne session en session courante. R est propre à un seul résultat ; A est l’acteur déclaré. Une confirmation doit suivre ce résultat sur la même session, la même tâche et le même reçu, avec un autre acteur. L’outil ne vérifie pas l’identité physique de ces acteurs ni l’authenticité des déclarations.

Pour une lecture programmatique hors ligne, [reader.cjs](./reader.cjs) expose `readIncident(trace)` et `showReport(projection)`, sans dépendance tierce. La projection fournit séparément les dates de l’accès et du résultat ; `asOf` est le dernier événement fourni, pas une nouvelle date de lecture. Un ancien succès reste historique après perte de connexion. Un refus, un arrêt, une incertitude sur l’effet ou une référence contradictoire empêche la conclusion positive, même après reconnexion. Le retour maximal est `CONSUMER_REPORTED`, **jamais** une autorisation ou une clôture automatique. Les libellés de vue ne modifient ni les statuts du projet ni le registre existant.

## Vérification

Exécution du 2026-12-17T11:14:25Z en mémoire V8, sans appel hôte. [Vérificateur](./verify.cjs) et [sortie reproductible](./results.json). Entrées représentées par les quatre fichiers exacts en mémoire ; lecture de fichiers et affichage de la sortie simulés, sans processus Node. Le script de la page a également été exécuté directement dans un DOM simulé. Le vérificateur compare son texte au module testé. **Ni navigateur réel, ni iPhone, ni intégration produit testés.**

- 5 exemples et 45 contrôles de comportement. Quatre régressions du premier prototype : lecture après échec sans annonce préalable ; changement de profil sur le même appareil ; changement de session signalé par une autre tâche ; échec métier masqué par la reconnexion. Avant correction : les trois premiers admettaient la confirmation ; le dernier perdait l’échec. Après correction : aucune confirmation indue, et le dernier garde `FAILED`.
- 64 ordres complets ou partiels des quatre événements nominaux (sans répétition) ; seule la séquence complète ordonnée accepte la confirmation.
- 1 024 combinaisons binaires sur les liens du résultat et de sa confirmation. Une seule cohérente, toutes les autres écartées. Il s’agit d’une matrice calculée, pas de 1 024 incidents réels.
- 30 entrées invalides rejetées et 40 contrôles de la vue simulée, dont l’effacement d’un ancien résultat en cas d’erreur et le maintien de la réserve finale lors d’une relecture antérieure.

**Retour arrière :** ne plus ouvrir ni consommer le lecteur. Les ajouts sont isolés dans ce dossier de preuve ; aucun service, branche d’autrui, état partagé ou paramètre de production ne change.
