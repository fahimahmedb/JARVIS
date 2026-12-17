# M06 — Continuité après déconnexion locale et limite de publication du compagnon

Mandat de travail : version [main `eec852a9`](https://github.com/fahimahmedb/JARVIS/blob/eec852a9579c343bd26b391ebfaa1d9864e9fd73/docs/JARVIS-Realignement-Agents-2026-12-17.md#M06), blob `8892008c24d335f1de054f56235dbee350e92921`. Ne pas refaire le raccord local déjà établi. Deux nouveaux points peuvent changer la décision de reprise ou de remise.

## Terminal réellement perdu, veille du banc intacte

**PASS DEV de la perte d’un vrai pseudo-terminal Linux.** [Candidat M01 `832c8b2`](https://github.com/fahimahmedb/JARVIS/blob/832c8b222a25356bf18a5a964de3acdde4c07212/dev/m01/document-worker-closure/packaged-service/REAL-TTY-LOSS.md), harnais blob `7f9f0d3ef935dee2eb148e9c30fb5a80543b0ded`, même paquet 0.0.3 exact au SHA-256 `9379117615b1b59a69be155c31cd0742e74b332724cb88ab01d1846b6ebc935a`. Rejeu indépendant : **tous les champs du reçu identiques hormis les durées**. Ordre effectivement vérifié : veille armée, admission signée depuis le PTY, fermeture, vrai SIGHUP du déposant par le noyau, lancement non interactif unique après fermeture, puis lecture du même reçu dans un autre processus après retrait des sources. Aucune relance manuelle pendant ce passage, un seul cadre M05 avec l’avis vérifié. Le [reçu du contre-rejeu](real-pty-loss-independent.synthetic.json) ne mesure pas une cadence du produit : le test impose un délai de ~0,8 s et ne s’installe pas.

Ce n’est ni une session SSH distante, ni le gestionnaire réel/systemd, ni l’arrivée privée sur l’appareil. Cela réfuterait un **besoin du terminal local** pour cette fixture exacte, pas un besoin de démarrage indépendant sur Oracle. Prochain consommateur M01 : l’hôte et le gestionnaire effectivement admis, hors anciens lanceurs, avant toute preuve de service durable. Rejeu selon la commande de la doc M01, CPython 3.12.16 Linux x86-64, dpkg-deb 1.22.22, exit 0.

## Réception lorsque l'écriture du compagnon s'interrompt ou expire

**PASS DEV borné du [correctif M03 `1fe5bfb`](https://github.com/fahimahmedb/JARVIS/blob/1fe5bfb2565cbfcf324809ba4a162f9e3ed77a5b/jarvis/authorized_advice_wake.py)**, source wake `efb82cff9efc4d8fe5baba0f4562113a48b53989`, lecteur `0bfb32004858bb58b19d9f4167107390c17c5283`, test `fd937171e5ed7b17a40dd1d11710d4fa8b72578e`. M06 n’a exécuté que les deux nouvelles frontières, sur le correctif (pas de reproduction d’un ancien défaut) :

1. Le droit d’écriture du producteur expire sur l’horloge de fixture après préparation durable et avant publication. Le reçu documentaire reste le même ; seule la lecture de compteurs reste autorisée.
2. SIGKILL réel d’un worker jetable après création du lien mais avant fin de publication : paire non complète du point de vue du lecteur. Aucun avis publié ni reprise automatique par un autre réveil ; reçu historique identique, une seule tentative.

> `python3 -BS -m unittest -v tests.test_m03_authorized_advice_wake.AdviceWakeDevTest.test_owner_expiry_after_pin_fsync_does_not_make_advice_visible tests.test_m03_authorized_advice_wake.AdviceWakeDevTest.test_actual_death_with_private_sidecar_still_linked_exposes_no_advice` — **2/2**, CPython 3.12.16 Linux, exit 0. Même fermeture de 32 sources du wake M03 (deltas exacts de 3 blobs). Pas de revendication d’atomicité universelle à toutes les horloges, de stockage durable ou de révocation postérieure à une remise. Le paquet 0.0.3 du test PTY n’intègre pas implicitement ce nouveau correctif : figer la fermeture exacte avant une prochaine composition, ne rien réinstaller.

Aucun modèle ou Oracle lancé, pas de changement d’autorité, coût, STOP réel, appareil ou action utilisateur. R09 reste PARK.
