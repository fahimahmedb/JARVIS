# M05/R07 — Le seul résultat et le retour du login, sur un vrai HTTPS local

**Manque supprimé en DEV.** Le banc ASGI précédent prouvait la garde mais ne
vérifiait pas un vrai listener HTTPS ni le retour automatique d’une ouverture
unique vers le résultat après connexion. Il montait aussi le vrai tableau de
bord en mémoire sans lui demander une surface réseau limitée. Ici, un
client vérifie réellement un certificat de fixture sur un socket
**127.0.0.1 uniquement**. Le front de test ne permet que le seul GET de
lecture et le formulaire, le login et le logout Basic **natifs Hermes** ;
aucune autre API du tableau de bord, création de tâche, action, WebSocket ni
page de profil.

- Sans session, le lien du résultat déclenche le login stock puis **revient
  au même lien**. Aucune seconde adresse ni jeton dans le lien. La page de
  connexion reçoit une règle limitée aux ressources de sa propre origine.
- Avec une session de test valable, la fenêtre et le bon droit, le client
  TLS reçoit exactement le reçu produit par le vrai réveil signé M03, avec
  l’avis contradictoire et les mêmes citations (7 pièces / 19 recherches / 3 occurrences).
  Une seule tentative ; le corpus fictif a été retiré avant la lecture.
  Avec cette même session, les autres routes, une méthode d’écriture sur le
  résultat et une sélection de tâche en query restent refusées.
- La fenêtre locale utilise la garde déjà testée à 899/900 s. À échéance
  simulée du compteur monotone, le serveur s’arrête réellement ; la connexion
  locale au même port n’aboutit plus. Cela ne vérifie pas la durée réelle
  de 15 minutes en transport et ne stoppe pas une configuration Tailscale.

[Reçu](single-result-loopback-receipt.json). Rejouer depuis la copie DEV
M03/M04 assemblée comme dans [la garde de fenêtre](PRIVATE-TRIAL-WINDOW-DEV.md).
Le stock Hermes, son venv actualisé et le client TLS utilisé sont explicites ;
aucun certificat n’est installé dans la confiance du système et l’identité
Basic générée est détruite avec la fixture :

```sh
PYTHONDONTWRITEBYTECODE=1 /chemin/venv-hermes/bin/python -B \
  dev/m05/lease-readback/test_single_result_live_loopback.py \
  --hermes /chemin/hermes-exact --scratch /chemin/dossier-dev-isolé
```

## Intervention utile, pas de commande à deviner

Sur l’instance prévue, le Python ordinaire est présent mais ne charge pas
le runtime Webapp (FastAPI/Uvicorn absents, stock Hermes historique non
lisible via ce connecteur). [Le paquet M01 0.0.5](https://github.com/fahimahmedb/JARVIS/blob/f80cf9d55a4edbbbf113a339ff0dbb241540e8ba/dev/m01/document-worker-closure/packaged-service/unit-examples/TRANSIENT-FIXTURE-TRIAL.md)
est le **worker**, pas le listener Hermes. Le Mac ne présente ni application
Tailscale dans Applications ni CLI accessible ; il n’est pas une autre route
privée vérifiée. Ces constats en lecture seule n’affirment pas qu’aucun stock
protégé n’existe. Ni installation, ni compte, ni relais alternatif ajouté.

L’équipe doit disposer du **backend exact démarré localement sur la cible**
et vérifier le résultat ainsi que son refus sans session. Une fois prêt,
le titulaire **déjà habilité** doit attacher seulement ce backend à la
nouvelle fenêtre privée de 15 minutes, confirmer qu’aucun autre service
n’est publié et garder sa fermeture vérifiable. Le lanceur n’enregistre les horodatages de départ qu’une fois : une reprise ne remet
pas les quinze minutes à zéro. Au déclenchement M05
vérifie l’URL, le refus hors session et l’heure de fin ; ensuite le
propriétaire ne reçoit que le lien à ouvrir dans Safari. La page de connexion,
si Safari n’a pas déjà sa session native, redirige après connexion vers
ce même lien. Aucun ancien lanceur consommé, changement global d’autorité,
port public ni durée démarrée dans ce lot. **L’accord pour l’essai est reçu.**
