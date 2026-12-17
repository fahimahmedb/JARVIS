# M06 — Contrôle indépendant du choix documentaire à une lecture

**Verdict :** le filtre déterministe M04/R08 fournit une preuve datée utile dans deux cas où la lecture basée seulement sur la récence ne conclut rien. Il ne prouve pas une contribution Astra, un apprentissage ni un coût réel inférieur. Réutilisable comme comparaison DEV, sans adoption opérationnelle.

[Mandat et cas gelés avant exécution](https://github.com/fahimahmedb/JARVIS/blob/462c1871ca6c4db9418fe7c0fdf27981943f5318/dev/m06/holdout/R08-SCOPED-READ-PREREGISTRATION.md). Candidat immuable `25e68f8cbdfe2e2a42021ccb8fa7a3081eb89e88`, blob `d60356c3a9f8ddc2f3ef86c05a2bead8cf08fd62`. **16/16 bras**, budget de 1 lecture par décision. **6/6 refus** contrôlés : octets exacts mais portée interne discordante, retrait pendant le chargement, droit déjà absent. Le dernier cas fait zéro lecture ; les deux précédents ne produisent ni avis ni citation. Aucun cas d’auteur ni oracle TERNE/SABLE repris.

| Frontière | Référence par récence | Filtre de portée |
|---|---|---|
| Même version, plus récente dans un autre environnement, cible exactement au bord inférieur | Lit hors périmètre, pas de preuve cible | Lit le FAIL de la cible et recommande de suspendre la reprise |
| Même horodatage au bord supérieur, mais résultat d’un autre sujet classé devant | Lit l’autre sujet, pas de preuve cible | Lit le PASS daté de la cible sans prétendre qu’elle fonctionne actuellement ni permettre le déploiement |
| Deux preuves cibles et une seule lecture | Abstention sans lire | Même abstention : aucune lecture ne suffit à écarter la contradiction |
| L’observation de la cible est juste hors fenêtre, l’autre concerne une autre version | Lit une pièce avant de conclure manquant | Même réponse sans lire |
| Une seule preuve au bon périmètre | Même résultat | Même résultat |

Dans les cinq cas à retour exploitable, **3 constats réellement étayés** contre **1**, et **3 lectures contre 4**. Il ne s’agit pas de trois bonnes décisions contre une "fausse réponse" : le recul de la référence était prudent mais moins informé. Le résultat serait réfuté par une citation d’un autre sujet ou environnement, une promotion en usage actuel, une contradiction ignorée ou un avis malgré révocation. Le comparateur n’est pas un concurrent adaptatif ni un vrai modèle : un autre filtre de portée déterministe pourrait faire pareil.

[Script](m06_r08_exact_scope.py) et [terminal](r08-read-boundary-result.synthetic.json). À partir des [sources R08](https://github.com/fahimahmedb/JARVIS/blob/25e68f8cbdfe2e2a42021ccb8fa7a3081eb89e88/dev/m04/evidence/r08-scoped-read-pins.json), conserver le paquet `jarvis/__init__.py`, le noyau, le modèle utilitaire et les dépendances M04 documentaires au même commit ; ajouter la fixture `dev/m06/holdout/r08-read-boundary.synthetic.json` et le script à la racine du scratch, puis `GIT_CONFIG_GLOBAL=/dev/null PYTHONDONTWRITEBYTECODE=1 python3 -BS m06_r08_exact_scope.py`. Sept blobs source et le corpus exact contrôlés, CPython 3.12.16, Linux, exit 0. M04/M02 peuvent brancher le filtre si le consommateur effectif a déjà un index qui porte un sujet, une version, un environnement et une date fiables. L’index seulement déclaré ou une date observée ne deviennent pas des droits. R09 reste PARK ; aucun résultat R8, F29, N4/N5, ni accès Oracle ou corpus réel.
