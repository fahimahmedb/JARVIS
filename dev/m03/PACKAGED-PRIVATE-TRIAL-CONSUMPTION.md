# M03 DEV : la remise prévue à 15 minutes gardera le même reçu et la même échéance

**Mandat** : priorité M03 du commit `eec852a9579c343bd26b391ebfaa1d9864e9fd73`. Le résultat fictif convenu pour l’iPhone reste `7290a188…` avec la citation **E04:1 TEST/FAIL**. Ni le nouveau profil textuel ni les canaris de modèle ne remplacent ce sujet. Le banc ci-dessous ne réalise **aucune** remise à l’iPhone.

## Le raccord éprouvé sur les bonnes versions

L’image exacte M01 0.0.5 (`5302e16a…`) est extraite et son worker est lancé une fois, après sortie du producteur, en copie DEV sans installer de service. Elle exécute le M03 `4fc85ec`, puis le miroir est retiré. Deux signatures de lecture **de fixture** sont établies pour le même destinataire et la même demande, séparées des fichiers du worker. La signature ancienne de 120 s est authentique mais ne couvre pas une fenêtre de 900 s. La signature de fixture compatible de 930 s ne prolonge ni l’accès ni le chrono de la fenêtre. Elle n’est pas un droit de production.

La remise consomme le même SQLite et la même tentative, en utilisant le garde M05 `1b097cb`, sans HTTP ni réseau. L’ancrage UTC/monotone/boot de l’activation synthétique appartient au contexte de confiance, pas à l’utilisateur du navigateur. Les deux consommateurs sont de vrais processus distincts ; les points du temps de l’épreuve sont contrôlés, pas 15 minutes écoulées sur l’hôte.

| Cas | Observation |
|---|---|
| Consommateur initial | Même avis à 0 et à 899 s. Neutre à 900 s, y compris si préparé juste avant. |
| Nouveau processus à +20 s | Même reçu, mêmes octets et même deadline initiale à +900 s. Une nouvelle ouverture à l’échéance ou sous un autre boot est refusée. |
| STOP du projet fictif puis nouveau consommateur à +30 s | Signature valide et fenêtre encore ouverte, mais la remise est entièrement masquée. Le reçu historique reste intact, aucune deuxième tentative. |

[Reçu de la composition](evidence/packaged-private-trial-consumption.synthetic.json), un seul bail et une tentative. Exacte empreinte de la trame d’avis : `596b00f4…`. Le contrôle du consentement par le vrai plugin et l’essai HTTPS de boucle locale appartiennent à M05 et ne sont pas répétés ici. Le vrai opérateur doit toujours fermer la route extérieure : cette preuve n’attribue aucune action à Tailscale, au gestionnaire Oracle, à Safari ou au propriétaire.

## Reproduction bornée

Dans un répertoire privé neuf `stage` :

- `harness/test_packaged_service.py` et les trois fichiers `harness/lazy-mirror/{test_packaged_service_lazy.py,service_fixture.py,service-pins.json}` viennent des chemins correspondants de [M01](https://github.com/fahimahmedb/JARVIS/tree/f80cf9d55a4edbbbf113a339ff0dbb241540e8ba/dev/m01/document-worker-closure/packaged-service). `package-source` contient les 37 fichiers épinglés par le manifeste, sans données, clés ou états de projet.
- `browser-source` reprend la source M03 au pin [`4fc85ec`](https://github.com/fahimahmedb/JARVIS/tree/4fc85ec6bdaa56ccd9e6b9eabc1775c88bdc7090) et les six blobs M05 [`1b097cb`](https://github.com/fahimahmedb/JARVIS/tree/1b097cbb7c378f7c87e6fd2fdc1132bae0b2771c/dev/m05/lease-readback) épinglés dans le [pilote commun](packaged_trial_readback.py). Le paquet garde son lecteur par défaut ; le banc de ce reçu n’utilise pas le second profil documentaire.
- Exécuter `python3 -IBS dev/m03/packaged_trial_readback.py /chemin/stage` sous l’identité ordinaire, avec Git, SQLite, OpenSSL et l’outil d’extraction Debian existants. L’archive et les processus de fixture sont supprimés à la fin. Aucun cgroup/service ou port n’est configuré.

**Limite :** aucune URL réelle, aucun appareil, aucun tunnel ni droit live. Le travail de l’hôte reste dans le périmètre M01/M05. Le raccord de preuve n’allonge ni le bail documentaire de 30 secondes ni l’autorisation déjà consentie.
