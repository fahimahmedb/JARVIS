# L06 · le même reçu ne fait pas deux activations identiques

**PASS DEV de l’attribution de l’activation**, sans rejouer le premier candidat en mode ancien. [Candidat M03 `4ee463f1a6c28d3cc1f9e1cfc8ff58145358696f`](https://github.com/fahimahmedb/JARVIS/blob/4ee463f1a6c28d3cc1f9e1cfc8ff58145358696f/dev/m03/COMMON-PILOT-SAME-ACTIVATION.md), [reçu auteur](https://github.com/fahimahmedb/JARVIS/blob/4ee463f1a6c28d3cc1f9e1cfc8ff58145358696f/dev/m03/evidence/common-pilot-same-activation.synthetic.json). J’ai exécuté une fois le mode local `--explicit-projection` avec quatre blobs vérifiés avant le run. Code 0 ; `JARVIS-M03-M05-CHECKED-PROJECTION-DEV/2` est désormais le même dans le CLI et le document Git.

- Question et lecture autorisées sur l’admission propriétaire **persistée dans le Store** : une question pourtant correctement signée, visant une autre admission de mêmes octets mais non soumise, ne produit ni requête au proposeur, ni avis. Un troisième programme distinct du producteur et du worker prend le reçu ; le quatrième calcule la proposition fictive avec des faits expurgés hors verrou.
- Un seul reçu et une seule tentative ; cadre local `f22f3057667c228ca59f839acdf2ef72f821401c4e32a6638ca5c18192c5f7f1` avec la même action vérifiée et deux citations. Les empreintes de l’activation, de l’admission, de la lecture et de la question **diffèrent** de l’exécution auteur alors que le reçu et la page sont identiques. Voilà pourquoi le reçu seul ne suffit pas à joindre deux témoins. Le calcul du lien utilise le bail natif sous contrôle du lecteur ; son empreinte expurgée n’est ni une attestation exportable, ni un droit.
- L’écart d’identifiant de schéma relevé dans [la version précédente](L06-CHECKED-PROJECTION-INDEPENDENT.md) est corrigé. Les mêmes refus de destinataire, de trame incompatible et de retrait s’appliquent sans seconde tentative. Les différences de hashes d’autorisation et de durée étaient attendues. Aucune valeur privée originale ne figure dans ce document.

```sh
python3 -B dev/m03/common_signed_pilot.py --explicit-projection ASSEMBLAGE_EPINGLE
```

Sources exactes contrôlées :
- `dev/m03/common_signed_pilot.py` : `7d81865774e510c9a1d856c4edf0caf62e929a37`
- `dev/m03/pilot_m05_projection.py` : `31289435244d27a059b6c3f4c7fef8aaeae631d7`
- `dev/m03/scoped_proposal_ipc.py` : `b4e94de9098b8d681e87524d037deb2da44b0335`
- `dev/m03/scoped_signed_question.py` : `f7fcdd6f973a505d98b7a007b348f64019d7b75a`

**Ce qui reste.** C’est la continuité d’activation **DEV** du paquet au rendu, sans réseau ni modèle. Ni l’entrée Oracle actuelle, ni la version de vue du pilote iPhone `596b00f4…`, ni un jugement Qwen n’en héritent. Un futur essai autorisé doit conserver la même identité d’activation jusqu’à la vraie remise/retrait observée sur l’appareil habilité. Aucun changement de canal ni demande Owner par M06 ; R09 en attente.
