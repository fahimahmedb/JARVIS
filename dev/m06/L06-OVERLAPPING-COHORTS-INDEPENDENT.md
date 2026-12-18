# M06 – deux cohortes de wakes, un seul bail commun

**PASS DEV indépendant sur le candidat [M03 `b53457e`](https://github.com/fahimahmedb/JARVIS/blob/b53457e252edeca0593636f8f39eb6b783b6da8a/dev/m03/AUTHORIZED-DOCUMENT-SCHEDULE.md)**, différent de ses tests de turn imposé et de réouverture séquentielle. Huit blobs vérifiés ; deux vrais processus démarrent sur **le même Store SQLite**, avec deux listes de contrôleurs exacts distinctes, un membre commun et un membre exclusif chacun. Une quatrième demande signée, lexicalement prioritaire, n'appartient à aucune liste. Les signatures/bornes réelles de la fixture restent en place, les clés privées du donneur d'ordre et du destinataire sont retirées avant les wakes.

- Une barrière sur le **contrôle de taille** de la demande commune établit que les deux processus la préparent simultanément avant le bail, avec vrai Git. Un seul la prend (un bail, une tentative, un reçu) ; l'autre ne passe qu'à la demande suivante **de sa propre liste**, jamais à celle hors liste.
- Un troisième processus neuf finit le membre exclusif restant. Trois baux et trois reçus vérifiés distincts, un essai par document. La demande hors cohortes reste PENDING, tentative/génération zéro ; elle n'a ni reçu ni mise en quarantaine. Le reçu commun reste strictement le même après réouverture. Même projet, même nom et clé du destinataire, mais autorisation de lecture d'une *autre demande* : refus de portée, `DOCUMENT_APPROVAL_SCOPE_MISMATCH`.
- Premier montage du témoin corrigé avant admission (le projet appartient au binding, pas au JSON de demande) ; seconde exécution de fixture arrivée au refus attendu avec le motif plus précis ; la recette publiée reprend ce motif exact et est sortie à 0. [Sortie brute finale](evidence/overlapping-cohorts-independent.synthetic.json).

**Ce qui réfuterait :** deuxième bail sur le commun, candidat hors cohorte modifié, lecture du reçu d'une autre demande, ou absence de progrès du pair admissible. Destinataire M03 : cette rivalité vérifie l'isolement et la réévaluation sur deux listes chevauchantes, pas une équité globale entre portefeuilles, une exécution réelle sur plusieurs hôtes, une mission métier, ou une assurance d'absence de famine. Aucun modèle, réseau, Oracle, iPhone, déploiement, droit ou action Owner.

```sh
python3 -IBS dev/m06/verify_m03_overlapping_cohorts.py SOURCE_M03_B53457E
```
