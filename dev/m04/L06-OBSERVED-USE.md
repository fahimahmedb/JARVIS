# L06 : ce qui a été fait, et ce qui n’a pas été démontré

## Avis pour la remise

**Jarvis a traité le dossier fictif après la coupure du terminal du producteur.** Après connexion locale sur Oracle, le banc retrouve l’avis attendu : suspendre la conclusion sur `git.source`, car les résultats de test consignés dans le dossier ne concordent pas. Le désaccord vient des pièces de la fixture ; ce n’est pas un échec du véritable outil constaté sur Oracle.

**Ce qui reste à observer :** sur l’essai privé déjà convenu, le bon destinataire doit retrouver le même avis et les deux justifications sur l’iPhone. Une page de connexion ou les seuls compteurs ne suffisent pas. Une réussite démontrerait la remise de ce résultat fictif, mais pas l’usage des cinq outils sur des dossiers réels ni la continuité après la dernière déconnexion de l’hôte ou un redémarrage. Ne rouvrir ni le dossier historique ni un ancien lien pour obtenir cette preuve.

## Ce qui justifie cet avis

| Preuve | Portée exacte |
|---|---|
| [Réveil non-admin sur ARM et relecture signée](https://github.com/fahimahmedb/JARVIS/blob/387430e2bdd4e9110a7eada287655006e31fb25f/dev/m01/document-worker-closure/packaged-service/host-readiness/transient-trial-corrected-20261217.json) | Un vrai arrêt du terminal du producteur, le worker traite une fixture 7/19/3, le lecteur retrouve le reçu convenu après retrait de la source. Ni dossier réel, ni modèle, ni service permanent. |
| [Retour au même avis après connexion HTTPS locale sur ARM](https://github.com/fahimahmedb/JARVIS/blob/895c40af7aa5973e41636dbf3157cea639cb5fcd/dev/m05/lease-readback/oracle-arm-single-result-loopback-receipt.json) et [lien vérifié indépendamment reçu → vue](https://github.com/fahimahmedb/JARVIS/blob/fadd707238bf269a12eecafb22dc9d4299fa57a1/dev/m06/packaged-loopback-identity.synthetic.json) | Le contrôle indépendant relie le reçu exact et la même empreinte de vue, dont le renvoi TEST/FAIL. Les autres preuves ne sont pas déclarées appartenir à un seul processus. Ni route privée observée, ni iPhone. |
| [Canari natif Hermes–Qwen sur ARM](https://github.com/fahimahmedb/JARVIS/blob/8495eae80996b624a28a9386e29cec31253849ab/evidence/dot/m02-oracle-replay-20261217/arm-pure-tool-replay.json) | Le modèle a bien demandé un outil de test déterministe en mémoire ; aucune mission documentaire dans cet essai. |
| [Note documentaire historique dérivée](https://github.com/fahimahmedb/JARVIS/blob/d934407d03d6df1640635e4e7597f438e0b7c588/dev/m04/evidence/l06-tool-advice.json) | `git.manifest`, `git.source`, `python.syntax`, `task.verify`, `project.status` : exigences retrouvées, livraison déclarée, recette positive consignée dans **un seul** journal recensé. Usage réel non établi pour chacun ; ne pas joindre cette note à la fixture. |

Si une demande suivante doit établir l'usage d'un outil précis, il lui faudra une observation de l'appel effectif de cet outil liée à sa demande et à son reçu ; ni le nom dans le catalogue, ni un effet ressemblant à l'appel, ni un journal de recette ne la remplacent. Cela n'ajoute pas de condition au test iPhone.

**Revue M04 du cadrage du 17 décembre à 18 h 05.** À partir des [six sources épinglées](evidence/l06-observed-use-pins.json), [rapport reproductible](evidence/l06-observed-use-review.json). Six tests passés : valeur nominale, même comptage avec un autre reçu, mauvaise vue, fausse assimilation à l’iPhone, fausse assimilation du canari et source historique remplacée par une simulation. La commande `M04_L06_REVIEW_STAGE=/chemin/des/six/fichiers python3 -B -m unittest -v dev.m04.test_review_l06_observed_use` ne démarre aucun service et ne relit aucun document d’origine. Ce rapport daté ne constitue pas une attestation d’état courant ni une validation indépendante supplémentaire. Consommateurs : synthèse du projet, contrôle métier M05 après le vrai retour iPhone, M02 sans réemploi abusif du canari.
