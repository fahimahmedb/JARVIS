# M01 · Transmettre ce qui a réellement repris

Le [lecteur autonome](./relecture.html) sait maintenant préparer un **constat final à transmettre**. Il retire le besoin de recopier la chronologie ou le journal brut. Il n’envoie rien : le bouton ouvre un texte sélectionné, que l’utilisateur peut copier lui-même. Ce texte identifie le dernier constat, distingue l’accès et le travail, et indique la preuve précise qui reste à établir. Il ne contient pas les alias, identifiants de machine, chemins ni événements bruts. Ce n’est ni un registre, ni un verdict officiel de clôture.

## Parcours utilisable

1. Télécharger le seul fichier [relecture.html](./relecture.html) et l’ouvrir localement avec JavaScript. Choisir un exemple ou coller une petite trace **déjà anonymisée** dans « Ma trace anonymisée ». Ne pas coller le terminal, une adresse ou un secret.
2. Relire le statut de la connexion et celui de la tâche. Le curseur permet de revoir l’instant où le second connecteur est vu, puis celui de la bonne lecture. Revenir en arrière ne change **jamais** le constat à remettre. Une réserve reçue plus tard reste affichée même devant une étape historique positive.
3. Choisir **Préparer le constat à transmettre**. Si la trace change ou devient invalide, le texte précédent disparaît et ne peut pas être retransmis par ce bouton. Toute copie est volontaire et locale.

Le [lot précédent à `9a1ed208`](https://github.com/fahimahmedb/JARVIS/blob/9a1ed2081d0a07ffbdacfdc42ea80cfe4ca9f2ca/evidence/dot/m01-service-20261217/RECEIPT.md) séparait correctement la lecture du résultat mais n’avait pas de constats à remettre. Par exemple, copier simplement le texte visible après avoir reculé le curseur aurait pu faire circuler un succès historique après un nouveau doute. Le bouton rend ce succès indissociable de l’état final et du niveau de preuve.

## Rejeu distinct avec la preuve de M05

Le [résultat DEV R3 de M05](https://github.com/fahimahmedb/JARVIS/blob/ce4e5501a03c266b866d94c1353875fade7ddd4e/evidence/dot/m04-m05-consumer-20261217/r3-output.json) (blob `665e569b1f61eac6ebcc92048d650c8dfd7b6098`) a été relu. Le lecteur R3 a constaté trois séries `loading → ready`, puis `loading → signed-out`. Trois signaux de reprise sur B avaient donné une seule lecture dans ce test. Le 401 simulé a ensuite écarté la réponse et n’a rien montré après déconnexion.

**Ce que M01 peut en conclure :** ce reçu démontre un comportement de consultation sur données synthétiques, pas une présence actuelle d’Oracle, une identité de session M01 ou une reprise de la tâche d’origine. Notre nouvelle fixture « Consultation M05 déconnectée » rejoue seulement l’ordre des quatre signalements visibles ; ses dates sont **fictives** et affichées comme telles. Elle termine sur `UNKNOWN` / `UNKNOWN_REPRISE`, sans lecture M01 liée ni confirmation du consommateur. Les événements de chargement ne sont pas interprétés comme des actions hôte.

| Cas | Constat transmis par le lecteur |
| --- | --- |
| Les deux connexions et le retour de la lecture | Lecture constatée ; reprise non démontrée |
| Le reçu R3 M05 après le 401 DEV | Accès non établi ; reprise non démontrée |
| Confirmation indépendante, même tâche et même résultat (fixture) | Reprise signalée par le consommateur ; clôture non évaluée |
| Curseur arrêté avant un effet devenu incertain | Le texte à transmettre conserve la limite finale |
| Trace éditée, invalide ou changée | Ancien texte vidé, bouton indisponible tant que l’entrée est invalide |

## Vérifications faites, limites

Le 2026-12-17T11:23:05Z, Node `v24.24.0` a exécuté sans réseau les sources exactes, avec des doubles DOM et de lecture des fichiers (pas de navigateur). `verify.cjs` a comparé sa sortie à `results.json` : 7 vérifications d’exemples, 45 de comportement, 64 séquences, 1 024 liaisons (une seule complète), 30 entrées invalides et 53 vérifications d’interface simulée. Dix-sept vérifications supplémentaires, isolées dans [verify-inline.cjs](./verify-inline.cjs), ont rejoué directement le script embarqué de la page, également en DOM simulé. Le parseur HTML standard a contrôlé 25 identifiants uniques, quatre libellés, un rattachement d’interface et aucun élément chargeant une ressource ni attribut de gestion d’événement inline. Les cinq fichiers sont listés dans [HANDOFF-SHA256SUMS](./HANDOFF-SHA256SUMS). Reproduction locale depuis ce dossier : `node verify.cjs` puis `node verify-inline.cjs` ; aucune dépendance tierce.

Une tentative de monter une fixture HTML autonome dans le navigateur cloud a été refusée par sa politique d’URL. Pas d’essai navigateur réel ni de substitution. **Le prochain résultat de ce lot serait la réception effective du constat par un consommateur M05 en DEV, puis un contrôle indépendant de la preuve.** La production ne change pas. Aucun geste n’est demandé au propriétaire pour ce lot.

**Hors périmètre :** aucun diagnostic, effet ou qualification de la boucle, aucun accès Oracle, ni changement de droits ou de service. Aucun verdict Q18. Ce travail ne résout pas le blocage de l’exécution privilégiée.
