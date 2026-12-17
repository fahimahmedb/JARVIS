# M06 — vérification hors ligne de la consolidation à six rôles

17 décembre 2026 · **Conforme dans la portée documentaire. Bascule Dott non vérifiée.** Ce lot vérifie les arbres Git et les textes réels de la PR ; il ne rejoue pas le [témoin synthétique précédent](https://github.com/fahimahmedb/JARVIS/blob/3ad0fbc16aa7adbd8e2c6de3f46d0deeb09ff298/evidence/dot/m06-routing-20261217/RECEIPT.md#L7-L15).

## Sujet et preuves

- [PR #126](https://github.com/fahimahmedb/JARVIS/pull/126) ouverte en brouillon à la lecture. Base [`f4c015a`](https://github.com/fahimahmedb/JARVIS/commit/f4c015a33d55eaba33e0dae5d721d2738740f29a), proposition [`282082a`](https://github.com/fahimahmedb/JARVIS/commit/282082a2888d10457f11be44f089ce669499c860), qui a pour seul parent cette base. Arbres racines `80e23bcac7b82b0347f4ced78dd09a283c449cd6` et `15792911483b550cda7666131acb96018effe611`. La base est toujours la pointe de `main` au contrôle.
- [Programme exact](cutover_check.py), SHA-256 `8289ca4122e0588ac3ebdbdc7f9f518b58c2834f660508c12cfd50e84d2d5e33` ; [sortie JSON](terminal.json), SHA-256 `0495727c264533beba95e8ba44a220336980e8f94bf151f5473f72a41ee119aa` ; [empreintes](SHA256SUMS). Python 3.13.5 en mode isolé `-I -S -B -u -c <octets du programme> --transport lines` ; première ligne `READY`, dernière ligne de l’entrée `EOF-DOT`, sortie 0. Seuls les CR du terminal PTY sont convertis en LF pour le JSON publié.
- Acquisition par lecture autorisée du GitHub privé : deux inventaires récursifs complets et textes sélectionnés au SHA exact. Exécution Python sans réseau, sans checkout produit ni écriture de fichier. Le programme reconstitue 190 identifiants d'arbres de chaque côté (1053 et 1059 entrées) à partir des entrées, de leurs modes et de leurs identifiants ; il recalcule les identifiants Git des neuf blobs de base et seize blobs candidats lus en entier. Il compare tous les chemins et modes par inventaire ; il ne relit pas les octets de tous les blobs inchangés ni ne vérifie de signature de commit.

## Résultat

1. **Six fiches actives, neuf documents modifiés, rien de supprimé.** La comparaison complète ne touche aucun fichier produit, script, workflow ni droit. Les quatre anciens mandats sont réattribués sans doublon : Ingénieur transverse → M01, R08 → M04, R07 → M05, R09 → M06. Le corps historique de chaque mandat est conservé octet pour octet ; seule la bannière de désactivation et de rattachement est ajoutée. M02 et M03 restent dédiés.
2. **Historique et critères préservés dans la portée lue.** Une seule ligne d'organisation change dans chacun de `ETAT.md`, `MANDAT.md` et `ROADMAP.md`. Les treize lots, les sept INT et les sections d'arbitrage DEV / ressources vérifiées demeurent. Le contrat impose un seul écrivain, l'absence de relance d'un titulaire actif, aucun rejeu en cas de réception incertaine et une reprise manuelle conditionnée. C2 conserve STOP/NON_EXECUTED ; N4/N5 demeurent bloqués ; R09 reste en PARK.
3. **145 références locales et cinq ancres** des documents analysés concordent. Les liens externes et la masse historique d'`ETAT.md` ne sont pas parcourus ; ses lignes historiques restent strictement égales. Les ancres vérifiées correspondent aux titres exacts (règles locales ATX), pas à une visite du rendu GitHub.
4. **Quinze contre-exemples rejetés** par le témoin : ancienne rotation, poste dupliqué, alias mal attribué, ordre changé, rejeu, levée de STOP, faux PASS R09, activation non attestée, lien et ancre invalides, critère historique changé, altération d'un mandat, changement de code produit, entrée d'arbre omise, texte altéré. Ce sont des mutations de données en mémoire et non des incidents observés.

## Reproduction et suite

Sans téléchargement pendant l'essai, sur un dépôt local contenant déjà les deux commits :

```sh
D=evidence/dot/m06-cutover-check-20261217
(cd "$D" && sha256sum -c SHA256SUMS)
python3 -I -S -B "$D/cutover_check.py" --repo .
```

La commande de commodité ci-dessus lit les objets d'un dépôt existant et n'est pas le transport d'entrée utilisé pour le terminal publié. Il s'agit d'une recette dédiée à ces deux révisions, pas d'un validateur sémantique général ni d'un nouveau registre. Si la tête de PR ou sa base change, reprendre le diff matériel, revalider les pins et ne pas recycler ce verdict.

**Il manque toujours le reçu opérationnel.** Après admission explicite, vérifier le mécanisme de routage réel hors effet sur le SHA qui sera chargé, avec anciennes voies et effets réconciliés. Le premier tour réel autorisé doit consigner séparément les six cibles, la réception, le lancement, la limite et le résultat. Ni un "PASS" documentaire ni une branche GitHub n'attestent une activation, un STOP physique, une identité d'agent, un bail ou une capacité ancien/nouveau. Aucun geste Dott, Oracle, produit, accès ou Qualité R09 n'est exécuté par ce lot.
