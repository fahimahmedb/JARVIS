# M05 + R07 : état lisible quand aucun document ne peut être présenté

**17 décembre 2026 · proposition DEV hors ligne, non intégrée.** La consultation R3 exigeait un document même si le préparateur avait refusé le plan avant lancement, ou si aucun document n'était demandé. En répondant seulement « source indisponible », elle masquait la différence pour l'OWNER. La proposition sépare le statut lisible d'une preuve documentaire ; elle ne fabrique pas une recherche à zéro pour remplir la vue.

## Avant et après

- [Avant](status-only-before.json), les deux modules R3 d'origine et leur vue écartent l'enveloppe sans document : le refus préliminaire reste fermé, mais ni l'état `PENDING` ni son motif de refus ne sont visibles. Résultat du script à 0 car le témoin atteste ce comportement, pas un succès de l'ancien comportement attendu.
- [Après](status-only-after.json), la [proposition](status-only-proposal.patch.txt) appliquée en mémoire reconnaît cinq motifs fermés. Huit groupes de vérification passent, dont **11 enveloppes inadmissibles refusées**. Huit GET simulés, zéro réseau et zéro opération sur une tâche. Le retour au même document ne rouvre pas sa preuve brute.
- Les modules ont été compilés avec Babel déjà présent (Node `v24.24.0`, Playwright **paquet Node** `1.62.1`), exécutés avec doubles pour JSX, hooks, événements et réponses. Aucun navigateur, React/DOM réel, auth, nouveau handler serveur ou build. Les deux variantes utilisent la même [fixture](status-only-fixture.json) ; le scénario ne rejoue pas la [série R3 antérieure](https://github.com/fahimahmedb/JARVIS/blob/51c0e2225f48b780cabb1dbd928addfd67b7f38c/evidence/dot/m05-render-continuation-20261217/RECEIPT.md).

| Motif fermé côté client | Présentation proposée |
|---|---|
| `DOCUMENT_NOT_REQUESTED` | Aucune recherche demandée pour la source sélectionnée. Aucun nombre de correspondances. |
| `DOCUMENT_PLAN_REFUSED` | Refus avant lancement et état brut `PENDING` distinct. Rien ne dit que le travail a démarré. |
| `DOCUMENT_BUNDLE_CITATION_REQUIRED` | État brut `BLOCK` et preuve de clôture manquante. Aucun achèvement confirmé. |
| `DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN` | Effet antérieur inconnu ; aucune action de reprise proposée. |
| `DOCUMENT_LINEAGE_UNKNOWN` | Simple avertissement. Pas d'anciennes tâches ni de sentinelles affichées ; pas de minuteur de relecture automatique. Une enveloppe qui conserve des tâches malgré ce motif est refusée. |

Le profil M04 et les vérifications M03 restent les producteurs de leurs décisions. L'interface ne requalifie ni ne transforme aucun de ces cas en message de réussite.

## Contrat et limite d'adoption

- Forme proposée : `document: null`, `document_sha256: null`, `document_notice: <motif fermé>` dans l'enveloppe DEV existante. Pas de nouveau endpoint ni tentative de lecture d'une source absente. Motif déclaré et document présent sont incompatibles. Les champs d'enveloppe et de statut sont fermés pour cette variante ; une incohérence de portée ou tout faux statut d'exécution ou de STOP reste refusé.
- [Le profil M04](https://github.com/fahimahmedb/JARVIS/blob/bb614fbc3b041d1034d9143368124e86331a16ae/evidence/dot/m04-provenance-continuation-20261217/profile.json) distingue `NOT_REQUESTED` d'un zéro explicite ; [le contrôle préclaim M03](https://github.com/fahimahmedb/JARVIS/blob/058f2b344857be9ded57d5059ff4d437d421a847/evidence/dot/m03-preclaim-profile-20261217/RECEIPT.md) peut refuser sans toucher à la ligne en attente. L'indication n'est donc pas reconstructible de cette ligne seule : elle exige l'observation du contrôleur pour la décision et la portée actuelles. La vue ne doit pas interpréter seule le code d'une archive ou d'une erreur.
- [Le refus M03 du bail déjà lié](https://github.com/fahimahmedb/JARVIS/blob/9711cb5231d4299b879235555a1df4853d6ce921/evidence/dot/m03-bundle-fence-20261217/RECEIPT.md) et [les limites de copie partielle](https://github.com/fahimahmedb/JARVIS/blob/9a801ee4256701f521ef79b9a8762d2a653f6c40/evidence/dot/m03-partial-snapshot-20261217/RECEIPT.md) éclairent les autres motifs. Aucune migration/reprise ni restauration n'a été exécutée ici. Une réponse de lecture valable ne reconstitue pas l'autorité actuelle, ni un STOP confirmé ; l'état et les effets continuent à être séparés.
- [Le lecteur historique M03](https://github.com/fahimahmedb/JARVIS/blob/09e93e16286416d64fb950e67512307c8aab68b4/evidence/oracle/reuse/m03-native-restore-20261213/m03_read_status_dev.py) ne produit pas ce motif : il retourne un instantané fermé ou une indisponibilité, et le déclare sans autorité d'authentification. Un refus de droit doit rester un refus, et ne doit pas être remplacé par une réponse « état seul ». Le serveur doit encore démontrer provenance et liaison au bon projet, à la bonne décision et à la lignée actuelle avant cette remise. Aucun accès, changement de permission ou nouveau stockage n'est proposé.

## Raccord M04 vérifié sur les octets livrés

Le [cas nominal profilé](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json) et [son flux A](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-a.json) ont été lus sans retouche. M04 a également livré [les 209 octets exacts de C](https://github.com/fahimahmedb/JARVIS/blob/d84fbd1135baa58ede31bb4724e436741d9b5a83/evidence/dot/m04-provenance-continuation-20261217/status-only-c.json) et [l'exécution correspondante](https://github.com/fahimahmedb/JARVIS/blob/d84fbd1135baa58ede31bb4724e436741d9b5a83/evidence/dot/m04-provenance-continuation-20261217/STATUS_ONLY_EXPORT_RECEIPT.md) : « pas de recherche demandée », **aucune projection**, aucun état de tâche dans cette remise. Les contextes A nominal et C sans recherche ne partagent pas la même liaison. Le témoin ajoute un statut synthétique séparé et ne présente pas sa ligne comme une décision de M04. [Quatre contrôles supplémentaires](status-only-profiled.json) passent : projection A intacte sans achèvement, refus de mélanger l'identité d'A, un document résiduel ou un état de tâche dans C, bannière correcte pour C sans ancien détail ni zéro inventé, retour à A sans ouverture automatique.

## Recette native et identités de préparation

- [Extension proposée au test natif existant](status-only-native-test.patch.txt) : le cas de disponibilité doit aussi passer d'un document à un statut seul, masquer le détail et ne pas le rouvrir au retour. Le titre reste inchangé. [Analyse de syntaxe TSX](status-only-native-syntax.json) sortie 0, source `71134028651afbed85e7fa60f593b641783b9827`; **zéro test natif exécuté**.
- [Recomposition du paquet en mémoire](status-only-package.py) : trois sections changées sur le R3 sélectionné, le résumé et la fixture restent identiques. [Résultat](status-only-package.json) : **16 empreintes concordantes**, neuf unités Python compilées en syntaxe seule, **11 titres exacts maintenus**. Overlay candidat `598feb53b478c304b4d475c1c631cf189bebf622`; inventaire calculé **6 754 fichiers, 81 685 111 octets**, +3 923 par rapport au R3 sélectionné. Ce n'est pas une mesure de stock. Les limites et gardes existantes restent inchangées. Aucun writer ni builder n'a été exécuté, ni publié sous sa forme dérivée.

## Reproduction et suite

```sh
sha256sum -c STATUS-ONLY-SHA256SUMS
node status-only-witness.mjs "$OVERLAY_R3" status-only-proposal.patch.txt status-only-fixture.json red
node status-only-witness.mjs "$OVERLAY_R3" status-only-proposal.patch.txt status-only-fixture.json green
node status-only-witness.mjs "$OVERLAY_R3" status-only-proposal.patch.txt status-only-fixture.json profiled "$ARCHIVES_UTF8_JSON"
python3 -ISB status-only-package.py "$WRITER_HISTORIQUE" "$BUILDER_HISTORIQUE" \
  "$OVERLAY_R3" status-only-proposal.patch.txt status-only-native-test.patch.txt
```

Le mode `profiled` attend un JSON de chaînes UTF-8 d'origine, avec les clés et sources de [ce manifeste](status-only-profiled-inputs.json), sans ajout de LF à A ni C. Pour les deux sources de construction, réutiliser les [entrées exactes déjà épinglées](https://github.com/fahimahmedb/JARVIS/blob/51c0e2225f48b780cabb1dbd928addfd67b7f38c/evidence/dot/m05-render-continuation-20261217/RECEIPT.md) ; la composition n'émet pas de fichier exécutable. Les sorties de terminal ont été normalisées de CRLF à LF lors de l'archivage.

[Overlay R3 exact](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch). Les exécutions observées ont lu ces textes en mémoire. [Témoin](status-only-witness.mjs) SHA-256 `469a70581fdfff23d61d3c03ca02371d7511c9e55e086b1a66d601e4bbc51031`; [patch](status-only-proposal.patch.txt) Git blob `262b772a569f93200af7d250679a31d6da953aeb`. Résumé inchangé `920e255b6fe025a6c6880050775bdf6d9957e330`, core proposé `ad781a048db40b3964ae8443d3ffdc5aaa622ec4`, vue proposée `c4c2a6246f4cdbf16d722986e328632b43a4a02e`. Aucun fichier produit n'est modifié ; le patch est ici une pièce de revue, pas une application à la branche native.

**Prochain test utile :** faire revoir puis admettre la forme de remise côté contrôleur, vérifier le refus de cette forme sous session non admise et reproduire avec le véritable React/DOM sur le renderer approuvé. Si la proposition est retenue, ses deux nouvelles empreintes doivent être intégrées au Paquet R3 et les critères de son test doivent être ajoutés à la recette. Ne pas substituer l'ancien paquet sans revue. C01/C10 restent partiels ; C02/C07/C09 non validés. L'iPhone n'est utile qu'à la recette privée finale.
