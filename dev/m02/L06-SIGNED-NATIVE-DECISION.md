# L06 DEV : de la vraie remise authentifiée M03 au jugement Hermes

Le précédent banc M04 simulait le reçu extérieur. Ici, une nouvelle file
**SQLite locale** valide de vraies signatures Ed25519 de fixture : un
déposant autorise les sept fichiers synthétiques, le contrôleur M03 prend
un bail, M04 fait un passage lecteur + un passage de vérification, puis
un destinataire distinct authentifie sa lecture du reçu après fermeture
de la base. Les clés privées de fixture sont supprimées avant la prise de
tâche. Le lot réutilise `prepare_with_summary` au lieu d’invoquer deux
vérificateurs. Une seule preuve littérale admise est enregistrée par cas.

Le reçu et son empreinte ne confèrent pas un droit de jugement ou
d’exécution : l’avis M04 séparé doit correspondre au **même** sujet, au vrai
bail, à l’observation attendue et au reçu relu. Le second tour Hermes se
produit une fois le bail documentaire terminé et n’obtient que les faits
expurgés (outil, état de test, alias locaux, usage non établi). Le choix et
la prochaine action calculés par M04 ne figurent pas dans le message
outil. La proposition finale du fournisseur **simulé** ne devient un avis
qu’après comparaison indépendante avec le résultat attendu et un contrôle
actuel de remise. Le paquet n’effectue aucune action conseillée.

| Fichier pilote fictif | 7 pièces / 19 recherches / 3 occurrences | Décision recevable |
|---|---|---|
| Nominal | Oui et reçu relu | Vérifier l’usage de `git.source` sur une demande admise |
| Copie du même journal | Identique | Même décision, aucun usage déduit |
| Contre-preuve distincte | Identique | S’abstenir sur `git.source` et réconcilier la contradiction |

Trois décisions normales acceptées ; trois sorties adverses rejetées :
conclusion périmée, référence d’une autre tentative et usage inventé.
STOP bloque l’avis sur les trois dossiers sans réécrire leurs reçus.
Aucun déploiement, accès au dossier réel, Oracle ou appel à Qwen.
Les temps de vérification (~0,23 s par cas ici) concernent uniquement
la lecture locale, pas le modèle ni la production. Le test ne prolonge
pas le bail de 30 secondes ; le canari Oracle a montré qu’une requête
réelle peut être plus longue.

[Trace primaire](../../evidence/dot/m02-l06-native-20261217/signed-advice-native.json) ·
[Pins de l’assemblage DEV](../../evidence/dot/m02-l06-native-20261217/assembly-pins.json).
Assembler les blobs M04/M03 exacts dans un répertoire privé jetable,
en conservant les sources Hermes et dépendances épinglées en lecture seule :

```sh
python -B -m dev.m02.l06_signed_advice_native \
  --m03-fixture tests/test_m03_authorized_documents.py \
  --m03-fixture-blob 5ac857a2ccbcfbf02366c78d25df7bf3ee3970ad \
  --hermes-src "$HERMES_PINNED_CHECKOUT" --private-work-dir "$PRIVATE_SCRATCH"
```

Banc réversible uniquement. La séparation déposant/worker en processus
distincts est couverte par M03, pas rejouée ici : ce banc exécute la vraie
route authentifiée dans un processus de fixture puis la relit depuis un
Store réouvert. L’activation d’une capacité live et le transport privé iPhone
ne sont pas démontrés.

## Reprise et tentative croisée

Un même reçu authentique de la demande nominale est refusé pour les deux
autres demandes, même quand les compteurs sont strictement identiques.
La comparaison s’appuie sur l'identité et les empreintes des preuves du
contrôleur, pas sur les décomptes ou une nouvelle signature appliquée au
candidat.

Sur le cas contradictoire, un STOP suivi de RESUME est injecté après le
retour de l’outil mais avant la réponse du deuxième échange Hermes. Dans
ce banc, la garde suit le compteur d’événements du Store concerné avant
et après la lecture authentifiée. L'ancien tour est invalidé, sans nouvelle
remise ni modification du reçu. Le reçu archivé reste consultable après
reprise si l'autorité de lecture est fraîche ; ce n’est pas un droit de
livrer l’ancien avis. Hermes voit une erreur de connexion délibérée dans
cette dernière simulation, pas une panne du réseau. Le banc n'a pas
d’envoi externe : la preuve ne garantit pas la publication atomique d'une
future route réelle. [Trace des deux contrôles](../../evidence/dot/m02-l06-native-20261217/signed-advice-fence.json).

## Expiration et identité du destinataire

Dans chacun des trois dossiers, le contrôleur refuse aussi un droit de
lecture authentiquement signé mais déjà expiré, puis un droit signé par
le déposant à la place du destinataire. Une autorisation de lecture
encore valide du destinataire prévu retrouve le même reçu, sans renouveler
la demande du propriétaire et sans seconde tentative de lecture documentaire.
Le test a émis tous ces jetons avec des clés de fixture, sans modifier
l’horloge, et les valeurs ne sont pas publiées. La fenêtre de 120 s est
celle de cette recette, pas une permission ou une durée de production.
[Trace des refus](../../evidence/dot/m02-l06-native-20261217/signed-advice-recipient.json).

L’archive littérale est durable ; le candidat et l’avis M04 de ce banc
restent en mémoire. Leur reprise après mort du processus n’est pas
démontrée. Le résultat ne doit donc pas être affiché comme avis live sur
un client réel. Le compteur d’événements est conservateur : un événement
sans rapport peut faire recommencer le jugement, jamais la lecture déjà
confirmée. Ce banc ne démontre ni publication atomique vers un client
réel, ni reprise automatique d’un modèle ou d’un avis antérieur.

## Une conclusion exacte sans la contre-preuve ne passe pas

Le fournisseur doit maintenant citer les références de test exactes.
Avec une contradiction, les alias du banc **E04 ligne 1** et **E03 ligne 2**
sont exigés ensemble. Un fournisseur qui propose la bonne action mais
omet E04 est refusé : ni avis ni références ne sont remis. Les références
sont des alias fictifs, jamais des chemins réels ; elles ne lient pas à
elles seules un avis à une session privée de production.
[Trace](../../evidence/dot/m02-l06-native-20261217/signed-advice-citations.json).

## Choisir une règle directe pour le cas déterminé, nouveau jugement sans nouvelle lecture

Sous la même autorisation relue, la question **fermée** « quelle prochaine
action découlant des faits déjà vérifiés ? » peut être résolue par la règle
M04 directe. Les trois dossiers obtiennent le même avis et les mêmes
références contrôlées que dans le passage Hermes, avec **zéro échange de
modèle contre deux** par cas. L’analyse ouverte est explicitement refusée
par cette règle : elle n’autorise pas de modèle de secours ni de nouvelle
portée. Le gain de requêtes ne constitue pas un gain de justesse, de
latence réelle ou d’apprentissage.

Après STOP→RESUME, le tour ancien est refusé. Un contrôleur local peut
ensuite lancer **un nouveau jugement simulé**, distinct en portée, avec le
même compagnon privé encore en mémoire et une lecture du reçu revalidée.
Ce tour rend de nouveau l'avis d'abstention et ses deux citations
sans nouveau bail, lecture ou reçu documentaire. Cette partie **ne
démontre pas la survie du compagnon à la mort du processus**.
[Trace](../../evidence/dot/m02-l06-native-20261217/signed-advice-direct-and-resume.json).

## L’avis déjà vérifié revient après la mort du worker, sans source ni IA

Le consommateur M02 appelle `recover_authorized` dans **un nouveau
processus** ; il ne récupère pas une affirmation de preuve depuis un
stdout. Les autorisations du déposant et du destinataire sont signées
Ed25519. Le reçu est lié à une empreinte et relu sous cette autorisation ;
le JSON de la route n’est pas à lui seul un reçu signé exportable.

Sur le vrai Store M03 fictif, suppression du dépôt de test après l’arrêt
effectif du worker dans chacun des trois cas :
- Avant le commit : aucun résultat.
- Après le commit, avant le checkpoint du compagnon : les seuls compteurs
  sont disponibles ; **aucun avis ni appel de modèle**.
- Après checkpoint complet : la demande authentifiée fournit à nouveau
  l’avis d’abstention sur `git.source`, accompagné des preuves E04:1 et
  E03:2, **sans nouvelle lecture, nouveau bail ou appel de modèle**. STOP
  empêche de nouveau la remise.

Un bail par cas, zéro nouvel effet, zéro accès Oracle/production.
[Exécution](../../evidence/dot/m02-l06-native-20261217/recovered-direct.json) ;
[blobs exacts](../../evidence/dot/m02-l06-native-20261217/recovered-direct-pins.json).
`python -B -m dev.m02.l06_recovered_direct` dans cet assemblage DEV.
La liaison reste privée et le transport client réel n'est pas activé.
