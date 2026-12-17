# M03 DEV : coupure réelle du wake pendant le checkpoint privé

Le [wake natif](AUTHORIZED-ADVICE-WAKE.md) inscrit le reçu natif avant
d'écrire les deux fichiers privés M04. La paire n'est volontairement pas
réparée à partir des compteurs : une coupure laisse soit les deux preuves
lisibles, soit les seuls faits dont le reçu est authentifié.

    python3 -B -m unittest -v tests.test_m03_authorized_advice_wake

Ce prolongement tue uniquement le worker éphémère que déclenche le banc
synthétique, à deux points du **vrai writer** de la branche DEV. Aucun
code de production n'est instrumenté et aucun délai n'est modifié :

| Point de SIGKILL | Après nouveau wake et lecture signée du même reçu |
|---|---|
| Après écriture et fsync du premier fichier, avant le sidecar de pins | Le checkpoint partiel authentique est conservé tel quel, sans compléter la paire. Comptage seul, sans avis ni citation. |
| Après fsync de la paire, avant retour du writer au daemon | Le même avis privé reste vérifiable ; l'autre processus restitue E04:1 TEST/FAIL au destinataire authentifié après retrait du corpus fictif. |

Dans les deux cas, **un seul bail, une seule tentative, génération 1 et le
même reçu natif**. Le nouveau wake ne recommence ni le travail ni les
écritures. La vraie fermeture de processus n'est pas une coupure
d'alimentation ou un reboot de l'hôte. Aucun modèle, réseau, service actif,
Oracle ou dossier réel.

[Preuve expurgée des deux coupes](evidence/authorized-advice-checkpoint-cuts.synthetic.json).
