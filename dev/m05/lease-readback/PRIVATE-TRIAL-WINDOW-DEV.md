# M05/R07 — Fenêtre privée demandée de quinze minutes

La précédente fixture de lecture avait un droit signé de 120 s et un maximum
de fraîcheur de 110 s. Ces bornes suffisaient pour les essais locaux, mais pas
pour un lien que le propriétaire pourrait consulter pendant quinze minutes.
Le mécanisme de production n’est ni modifié ni élargi : **avant ouverture**,
il faut une lecture signée et une fraîcheur admissibles couvrant la fenêtre
de cet unique résultat fictif. Une ancienne autorisation, un résultat périmé
ou une durée supérieure à 900 s sont refusés ; aucun renouvellement tacite.

Le futur lanceur doit enregistrer **une seule fois**, juste avant l’activation,
les horodatages UTC et monotone du départ et l’identité du démarrage de l’hôte,
dans l’autorisation temporaire protégée. Les mêmes valeurs sont obligatoires en cas
de reprise ; elles ne viennent jamais d’une URL, d’un clic ou du nouveau processus.
Redémarrage de l’hôte, autorisation devenue inactive ou heure échue : pas de
réarmement. Un arrêt anticipé doit rester transmis au serveur par le contrôle
d’autorité du canal, distinct du compteur local. Le même mandat de fenêtre porte
en privé le sujet du navigateur, le destinataire, la tâche et l’empreinte du
**seul** reçu autorisé. Une autre demande authentique du même destinataire
reste interdite, sans changer l’autorité M03. Rien de cela n’est placé dans
l’URL ni le rendu.


La fenêtre applicative optionnelle expire à l’horodatage UTC annoncé, ou
dès que le compteur monotone atteint 900 s, selon le premier des deux.
Elle se vérifie avant lecture, avant reprise du droit, puis au dernier dépôt
de la trame locale. Une révocation ou une fermeture anticipée reste
possible. La fenêtre expire même si l’horloge revient en arrière ; un
pli déjà remis au transport ne peut pas être retiré rétroactivement.

[Reçu du test](private-trial-window-dev-receipt.json) : clock simulée en DEV,
vrai reçu et droit M03 de fixture et avis signé M04 unique. Le même résultat
est lisible à 0 et à 899 secondes ; le rendu devient neutre à 900 secondes,
y compris lorsque la préparation ou la résolution finale étaient déjà
validées, mais sans émission. Recréer le contrôleur à 300 s ne prolonge pas
l’échéance ; le créer après échéance ou avec un autre identifiant de démarrage
est refusé. Un autre résultat valide du même destinataire reste neutre dans cette
fenêtre. SQLite inchangée. Aucun test de route, serveur,
TLS, Safari, iPhone ni opération Oracle. Pour rejouer avec le banc M04 exact
(`16d050e`, voir la recette du branchement) :

```sh
python3 -B dev/m05/lease-readback/test_private_trial_window.py
```

**Fermeture de la route extérieure reste à réaliser par le mécanisme opérateur
habilité** : fermeture en fin d’essai, au plus tard au délai prévu, puis
constat qu’il n’y a plus de route. Ce garde empêche l’affichage après échéance
mais ne prétend pas fermer Tailscale. L’accord du propriétaire pour cet essai
et son souhait d’une fenêtre de 15 minutes sont compris ; aucun nouveau
consentement identique n’est requis. Aucun opérateur n’est configuré pour le
connecteur Oracle, aucun service n’est actif et aucun nouveau lanceur
opérateur distinct de l’essai historique n’est actuellement vérifié ; pas
d’ancien lanceur réactivé et aucune URL à ouvrir.
