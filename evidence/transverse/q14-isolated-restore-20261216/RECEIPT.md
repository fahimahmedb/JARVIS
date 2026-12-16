# Q14 — restauration et régression sur fixture isolée

Date : 2026-12-16  
Rôle : Ingénieur transverse  
Nature : preuve de compétence sur fixture synthétique uniquement

## Références canoniques au départ du lot

- Dépôt : fahimahmedb/JARVIS
- main : 085c995fa1822bfa2b72cf0cde241f7758e838f5
- ETAT.md blob : c545f6f61914e633add0730751485639b3d24c83
- MANDAT.md blob : 7e70cc8ad2c11bf31135ba49f27c8f24862b2224
- AGENTS.md blob : cc8adf9ab5ba620f242f64898aee50464778d1fc
- Rôle transverse blob : 16205405cbd553306c8f9d8cfd45be8f16ae63f6
- docs/transverse/QUALIFICATION.md blob : 623337dd2526fb1801330bbc57073638483f99c1

Q14 demande une fixture isolée restaurée et un contre-exemple, sans restauration réelle non admise. Aucun commentaire Q14 antérieur n'a été trouvé dans #21 ; le critère restait NOT_EXECUTED dans la recette consultée. Ce lot n'actualise pas la qualification globale du rôle.

## Exécution

- Témoin : witness.py
- Commande réellement exécutée : python3 -I -S -B /mnt/data/q14_witness.py
- Runtime : CPython 3.13.5, Linux x86_64
- Code retour : 0
- Résultat : 18/18 PASS
- Journal exact : terminal.log

Le témoin crée un arbre synthétique, calcule un manifeste SHA-256/taille/mode, copie le snapshot dans une zone temporaire isolée, vérifie le staging puis publie uniquement vers une nouvelle cible dans cette même zone. Le contenu source est re-vérifié après restauration.

Contre-épreuves réellement exécutées :
1. Destination préexistante : refus, marqueur existant préservé.
2. Snapshot altéré : refus avant publication, cible absente et staging nettoyé.
3. Symlink dans le snapshot : refus, cible absente, sentinelle extérieure inchangée.
4. Objet spécial FIFO : refus, cible absente.
5. Chemin manifest ../outside : refus.
6. Nettoyage du répertoire temporaire après le test.

## Challenge et limites

Le test établit uniquement le comportement de ce témoin sur un filesystem temporaire local. Il ne valide aucun mécanisme de sauvegarde/restauration JARVIS ou fournisseur réel. Seuls les octets, tailles et modes POSIX des fichiers réguliers sont contrôlés. Les propriétaires, ACL, xattrs, hardlinks, fichiers sparse, métadonnées de répertoires, formats d'archive, fsync/durabilité, crash, concurrence, course sur la destination, montages et permissions réelles ne sont pas qualifiés. Le rename local n'est pas une garantie de restauration atomique en production.

Aucun vrai backup, volume, fichier projet, service, runtime, hôte, réseau, Oracle, Quant-Trade, credential ou cible réelle n'a été consulté ou modifié.

## Verdict

PASS_SCOPE_Q14_SYNTHETIC_ISOLATED_RESTORE_18_ASSERTIONS  
UNKNOWN_REAL_BACKUP_AND_RESTORE_MECHANISM  
NO_CHANGE_REQUIRED_TO_PRODUCT_SOURCE  
PARK_REAL_RESTORE

La qualification réelle reste PARK jusqu'à l'admission explicite d'une cible et d'un chemin de restauration, puis vérification indépendante des métadonnées, de la durabilité, de la concurrence et de la reprise. Ne pas restaurer une cible réelle pour remplir Q14.

Aucun code produit, fichier canonique main, ETAT.md, branche d'un autre titulaire, PR, permission, secret, STOP, service, runtime, ressource Oracle ou projet réel n'a été modifié.
