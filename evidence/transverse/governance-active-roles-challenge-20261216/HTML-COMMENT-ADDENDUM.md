# Addendum Transverse — faux PASS via commentaires et blocs HTML

Date : 2026-12-16

Statut : `FAIL_SCOPE_GOVERNANCE_CHECKER_HTML_COMMENT_FALSE_PASS` / `PASS_SCOPE_SCRATCH_EXTENDED_FIX_10_OF_10` / `PARK_PR97_SHARED_BRANCH_UPDATE`.

## Canon courant

- Dépôt : `fahimahmedb/JARVIS`.
- Main observé : `fc4ca7b3fb365b98d95381884d4e81cf87bbe258` (`docs(M02): record JSON overflow parser challenge`, modification de `ETAT.md` uniquement).
- ETAT blob : `3e4576e78bb959cfe7e3cbf60f4aaa71bf9b2953`.
- MANDAT blob : `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- AGENTS blob : `60aacdfab4617ce65fbb07360c2ab221e604d411`.
- roles/README blob : `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`.

## Candidat exact et limites de propriété

- PR [#97](https://github.com/fahimahmedb/JARVIS/pull/97) : OPEN/DRAFT, `mergeable=false`, aucune revue GitHub formelle ni thread.
- Branche auteur : `support/transverse-governance-active-roles-20261215`, HEAD `48313e31d3106094b906ce34e31dd162abc8937e`.
- Checker relu : blob `3ab51e8ded9477eda01cdd2c3e3f5527dfcbf4d1`.
- Tests auteur : blob `db4cafc904c6513f13d2a724c2356196787640ad`.
- Comparaison actuelle main → PR97 : diverged, 24 commits en avance / 87 en retard ; merge-base `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`.
- Le challenge antérieur reste sur `support/transverse-governance-fence-challenge-20261216` : reçu blob `f161bad562a1eadb1038edee1a1d6ebcba01eaff`, patch fenced-code blob `3ac6e42429104f9ea4128a1984b6c1606b5f31a0`. Cette branche est evidence-only et 32 commits derrière main ; le patch n'est pas appliqué à PR97.

## Contre-exemple complémentaire

Le patch antérieur ajoute `strip_fenced_code` et appelle ce helper avant les regex de `validate_active_roles`. Il écarte bien les faux tableaux dans les fences Markdown, mais continue de scanner le texte brut hors fences.

Avec le checker exact et le helper exact du patch antérieur, le banc reproduit :
- registre visible actuel : accepté ;
- faux registre dans une fence Markdown : rejeté ;
- faux registre dans un commentaire HTML `<!-- ... -->` : faux PASS ;
- faux registre dans `<pre>...</pre>` : faux PASS ;
- faux registre dans `<div>...</div>` : faux PASS.

Les lignes du tableau et la déclaration de rotation à l'intérieur de ces formes sont encore consommées par les expressions régulières. Le commentaire HTML n'est pas rendu ; les blocs HTML sont des blocs non autoritatifs pour le registre Markdown. Le checker ne doit pas les traiter comme le tableau actif.

## Correction minimale évaluée en scratch

L'extension évaluée :
1. retire les commentaires HTML, y compris un commentaire non fermé jusqu'à la fin du document ;
2. refuse tout bloc HTML brut en début de ligne dans le registre, plutôt que d'en interpréter le contenu comme une table Markdown ;
3. conserve le filtrage des fences existant et la validation actuelle des identifiants, libellés, responsabilités et rotation.

Résultat CPython 3.13.5, scratch isolé, fonctions/constantes extraites du checker exact et du patch précédent, texte exact de roles/README au blob `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0` :
- registre réel : PASS ;
- fence, commentaire HTML, `<pre>`, `<div>` : tous rejetés par l'extension ;
- 10 assertions PASS.

Artefacts de preuve :
- script autonome : `combined_challenge.py`, SHA-256 `ba348f85842459da3af7ce8f86271398823669c7eabc7a3038497220b52f2679` ;
- sortie : `COMBINED_TEST_RESULTS.txt`, SHA-256 `45e3ce37c89d66e972a1c204a6437bf5e8e92c092851ea8b13d674a6c3aed40a` ;
- patch proposé après le patch fenced : `PROPOSED_FIX_2.patch`.

## Limites et décision

- Le résultat est un challenge ciblé des fragments exacts, pas une exécution du module complet `check_governance.py`, de `checker.main()` ou de la suite complète du dépôt.
- Le comportement du correctif étendu est exécuté dans le banc scratch ; le fichier `PROPOSED_FIX_2.patch` est une proposition, non appliquée et non vérifiée par `git apply --check`.
- Même principal GitHub que l'auteur PR97 : ceci n'est pas une revue indépendante ni une approbation formelle.
- PR97 est très divergente (87 commits derrière main), non mergeable et sans revue distincte. L'activité du fil précédent reste UNKNOWN.
- Aucun changement de PR97, branche auteur, main, ETAT, mandat, rôles, permission, protection GitHub, STOP, runtime, service, Oracle, Quant, coût ou activation.

Décision : `PARK_PR97_SHARED_BRANCH_UPDATE`. Ne pas rebaser, fusionner ou modifier la branche PR97 depuis ce lot de challenge.

## Prochain geste

Après réconciliation de la branche PR97 par son propriétaire, intégrer les deux étapes de correction, ajouter les contre-tests correspondants, exécuter le module complet et la suite du dépôt sur checkout exact, puis demander une revue GitHub réellement distincte. Ne pas promouvoir le patch scratch en PASS produit.
