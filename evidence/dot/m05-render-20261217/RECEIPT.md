# M05 + R07 : le lecteur ne réaffiche pas un ancien état après coupure ou refus

**17 décembre 2026 à 10 h 29 UTC · preuve DEV hors ligne, pas un rendu.** Sept scénarios ont réussi sur les deux modules R3 complets. Après coupure ou refus, le lecteur ignore les anciennes réponses, ne rouvre aucun détail et ne relance aucun appel automatiquement. Un nouvel instantané reçu après reconnexion reste distinct de l'ancien, même lorsque l'identifiant de tâche affiché ne change pas.

**Décision :** conserver l'abandon de l'ancienne lecture, le contrôle du délai et la fermeture du détail après perte de continuité. Ne pas traiter une indication réseau, une lecture reçue ou un identifiant réutilisé comme preuve de fraîcheur, de droit, d'exécution ou de STOP. Ce résultat porte uniquement sur l'état préparé pour la vue, pas sur React/DOM ni sur une session réelle.

## Ce qui a été exécuté

- [Entrée R3 sélectionnée](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch), Git blob `59778c3d3cb49ac29ff8e44cc5d911c836a53ea0`. Deux fichiers entiers extraits sans appliquer le patch : core 165 lignes `b98e569f635597d8f5cf5a63660de4f85ee58592` ; summary 334 lignes `920e255b6fe025a6c6880050775bdf6d9957e330`. Identités Git SHA-1 recalculées avant chargement par Node. Aucun composant navigateur, writer ni builder exécuté.
- Nouvelle fixture [RESTORE-M05-v1](fixture.json), SHA-256 `39ebbdeeaccb46ff8fc8ccb9eebd16cec6200ce13911736cdc818e49890c5645`. Deux documents courts fictifs et deux observations fictives avec le même identifiant de tâche ; le brut `done` est une donnée simulée, pas un verdict. Les trois projections D04-v1 ne sont pas reprises. Le [premier essai du lecteur R3](https://github.com/fahimahmedb/JARVIS/blob/ce4e5501a03c266b866d94c1353875fade7ddd4e/evidence/dot/m04-m05-consumer-20261217/R3-RECEIPT.md) reste une preuve distincte.
- Exact lecteur TypeScript chargé en Node v24.24.0; réponses/événements raccordés avec des promesses de test et `AbortSignal` réel. Horloge et déblocage des minuteurs contrôlés pour démontrer les délais sans les attendre ; cryptographie Node réelle, sauf la disponibilité du résultat d'empreinte, retardée explicitement dans le scénario 6. Des réponses anciennes et des refus sont simulés en mémoire. Aucun cache, service, session, credential, autorité ou restauration réels.
- **15 appels simulés**, tous `GET /api/status`, same-origin, no-store et sans redirection ; 10 corps acceptés à la lecture par le double, 0 requête réseau. Exécution de l'outil terminée avec code 0. [Script](reader-races.mjs) SHA-256 `57f89c036f5d59c72a4821090679c27a386f8f41d0120c229b53dfe0ce3dc9ac`; [stdout exact](terminal.json) SHA-256 `c74105472cc4affdb8c4c60efff7c747b03977da0664beb7bcfb0c60ab170f83`.

| Scénario | Observation obtenue |
|---|---|
| Corps ancien en cours, coupure, puis 403 au retour de connexion | Déconnexion locale ferme l'ancien détail. Le corps tardif est ignoré ; 403 conserve l'état indisponible, annule la lecture du refus et déclenche zéro réessai. |
| Ancien 200 arrive après le 401 de l'appel courant | État session non valide maintenu ; aucun corps de l'ancien 200 ou du 401 n'est lu, aucun réessai. |
| Nouvelle réponse acceptée avec le même identifiant de tâche visible | Nouvelle empreinte et état distinct ; détail fermé, ancien gestionnaire incapable de le rouvrir ; huit signaux sensibles restent `UNKNOWN`. |
| Trois signaux de reprise, en-têtes livrés à 8 001 ms de temps simulé | Un seul appel ; refus après dépassement du délai de 8 000 ms, avant lecture du contenu, même sans passage du minuteur. |
| Corps livré à 8 001 ms de temps simulé | Même refus à la réception du corps après dépassement, aucune publication `ready`. |
| Empreinte livrée à 251 ms de temps simulé | L'observation est consultable mais le détail ne se rouvre pas automatiquement ; une ouverture manuelle reste ponctuelle, même après le retour de l'empreinte. |
| Abandon du lecteur pendant l'appel | Ancien signal annulé, aucune publication de son résultat, aucun redémarrage par une demande ultérieure. |

Le terme « session non valide » désigne ici l'état `signed-out` de la vue ; aucun rendu de ce texte n'a été exécuté. Le `done` brut n'a pas été converti en achèvement vérifié. Les délais de développement simulés ne sont ni SLA, ni mesures d'appareil, ni preuve de révocation côté serveur.

## Reproduction bornée

```sh
sha256sum -c SHA256SUMS
node --disable-warning=ExperimentalWarning reader-races.mjs "$R3_CHECKOUT/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch" fixture.json
```

L'exécution observée a utilisé `node --disable-warning=ExperimentalWarning --input-type=module -e <texte exact> -- --source-stdin`, en transmettant les chaînes UTF-8 d'origine `patch` et `fixtureRaw` sur stdin. Le mode fichier ci-dessus est fourni pour reproduction locale sans installation ni réseau. Une comparaison exhaustive à [la sortie](terminal.json) suppose la même version Node. Les empreintes sont dans [SHA256SUMS](SHA256SUMS). Ce reçu est un résultat du rôle M05, pas une validation indépendante.

## Limites et prochaine action

- Playwright 1.62.0 est présent dans l'environnement de travail. Aucun exécutable WebKit, Chromium ou Firefox indiqué par Playwright n'y est présent ; le lanceur Chromium système indique également un binaire absent. Il n'y a pas de test DOM/React ni de rendu. Aucun téléchargement, installation, ouverture de navigateur, contournement du renderer ni service démarré.
- [Le reçu F24 historique de M06](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/ETAT.md#L960-L964) rapporte une continuité de sources seulement sur son snapshot, sans nouvelle restauration. RESTORE-M05-v1 ne consomme ni ne rejoue une restauration F24 ; F24 réel reste PARK.
- Le passage hors ligne n'atteste pas du comportement WebKit, des véritables événements Safari, du clavier/tactile/accessibilité, ni de la politique réseau ou de révocation. C02/C07/C09 ne sont pas validés ; [C01 et C10 restent partiels](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/lot-09/06_M05_GUIDE_OWNER.md#L7-L14). Les deux fenêtres historiques iPhone restent closes.
- Prochaine action sans OWNER : obtenir **par une voie admise** le renderer et le stock exacts, lancer les tests natifs sélectionnés dans un environnement autorisé, puis vérifier WebKit si l'exécutable est disponible. Ne pas demander le téléphone pour déboguer le lecteur hors ligne.
- Ultime passage sur iPhone réel, uniquement quand la voie privée est admise : l'OWNER confirme la consultation et les gestes usuels en conditions réelles (orientation/zoom/tactile, lecture des preuves, retour après verrouillage et reconnexion), sur le modèle qui doit être qualifié. Corréler un horodatage et les reçus serveur indépendants pour authentification/révocation et STOP/reprise, avec une fixture prévue. Il faut cette observation sur appareil, pas remettre l'ancienne fenêtre en service. [Critères exacts C01/C02/C07/C09/C10](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/lot-09/05_M05_IPHONE_CONTRAT.md#L35-L52). Aucun changement de code produit, de droits, de service, d'appareil, de PR ou de `main`.
