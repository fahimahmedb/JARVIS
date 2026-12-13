# Reçu BA M04 — préparation fonctionnelle, 2026-12-13
Verdict : PASS_SCOPE_M04_BA_PREPARATION_DOCUMENTARY (autocontrôle auteur, pas revue indépendante). BLOCK_REAL_M04_ADMISSION ; recette réelle non exécutée.
Base main observée c5e7c0e6780cfa4ad28d832df4c622fda6ace5c1 ; branche exclusive ba/m04-preparation-20261213. Sujet exact : [dossier BA](https://github.com/fahimahmedb/JARVIS/blob/59554e911fe2a888eaef58f545226e377b6de9ea/docs/oracle/m04/BA_PREPARATION.md), commit 59554e911fe2a888eaef58f545226e377b6de9ea, blob c528bc471d529ffa316a5c991e06c16afd8b229f.
Autorité : OWNER a attribué M04 BA et demandé préparation autonome ; MANDAT autorise écriture JARVIS. Métadonnées GitHub : dépôt private, push=true ; création de branche et fichier réussies. Ce n'est pas le droit du runtime M04. Aucun changement de permission. Pas de checkout local ou de commande Oracle. Arbre initial non tronqué ; aucun chemin M04 existant, aucune branche M04 recensée avant création. Périmètre réservé : dossier BA et ce reçu uniquement.
Contrôles exécutés :
- Lecture au SHA de MANDAT, AGENTS, ROADMAP, ETAT, roles/README et roles/ba, skills BA/recovery/autonomous/evidence/security/delivery, ADR-0004, CAPABILITES, SFD et preuves L04A/L05A et reçus L06A/L07A/L11A. Pas de projet tiers.
- Logs historiques L04A 53 OK et L05A 68 OK relus ; démo L05A 4 reçus, 0 vérification nouvelle au replay. Aucun rejeu, pas une mesure courante.
- Lecture des trois fixtures existantes et challenge de bureau : instruction hostile, hash exact sans validation métier, blob valide au mauvais tree, credential push, reviewer auteur, dérive HEAD. Corrections intégrées RG02/RG03/RG05/RG06. Pas de test runtime.
- Après écriture, lecture du sujet exact par API GitHub ; contrôle automatisé de la matrice : B1..B6 tous référencés, RG01..RG08 toutes référencées, M04-T01..T10 10/10 uniques. Contrôle structurel uniquement, non verdict d'exhaustivité sémantique.
- Compare GitHub base..59554e911fe2a888eaef58f545226e377b6de9ea : ahead=1 behind=0, unique ajout docs/oracle/m04/BA_PREPARATION.md 74 lignes, aucune suppression. main relu identique à la base. Aucun workflow dans l'arbre initial, aucun run déclenché volontairement ; pas d'affirmation sur facturation globale.
Décision BA : proposer mission réelle de décision L06/F14 sur JARVIS read-only, pas de simple hash ni de consolidation ETAT. Option à arbitrer selon besoin actuel avant gel. Recette M04-T01..T10 prévue seulement. Preuve de permission read-only effective du runtime, confinement, M02/M03 applicables, admission OWNER distincte, revue et recette OWNER manquantes. UNKNOWN revue indépendante ; PARK autres projets et nouvelles capacités. Aucun changement ETAT, intégration ou promotion.
Passation : Coordinateur réceptionne le SHA et demande revue indépendante du dossier ; arbitre mission et, une fois preuves techniques réunies, admission bornée OWNER. Aucun travail BA admissible supplémentaire identifié hors retour de revue, écart matériel ou admission. STOP sur frontière réelle ; ne pas rejouer les acquis.

## Delta BA — reprise OWNER 01h47 (Sentinel_e9f1533f9ad481918e923618432ef318)

Autorité : consigne transmise dans chat, pas vérification du Sentinel lui-même ; préparation indépendante JARVIS/fixtures uniquement. Main observé 2c93a0fdd1deb1119b850cd71a34e8e1aa8daa8f, ETAT 6a556a26c858b91a1c2dc7d8d8faa8111367cff6, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df, AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce, ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682, rôle BA 13a6a4aab7bca43936b46a97346f01081e195540 ; HEAD BA initial ba77225d337a1b651919c62910014a9eb8bebc1b, reçu initial 83ce8dfa1845cfd43217e36fadf7558db43ceaa9. Dépôt private, push/pull/admin true pour le connecteur BA, pas identité M04. Aucun changement de permission.

Contrôle réellement exécuté : 7/7 chemins candidats récupérés à main en base64, SHA-1 Git blob recalculés (témoin abc correct), 7/7 identités exactes, 62247 octets ; comparaison aux prédicats statiques de L06A : 4/7 chemins imbriqués refusés, 1/7 dépasse 16384 octets (ETAT 38653), 2/7 satisfont seulement les deux prédicats ; aucun verdict d'admission. Code lu : tools.py 99ca8d04a6b01a396cf2a45fe462362451e4c60d, core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601, memory.py 6c2328b5c22667545577d23dfa00878dd51961b4. Challenge : troncature silencieuse avec SHA complet ; correction minimale de RG02/RG03/RG05 et T01/T02/T04 dans §9, sans changement des seuils produit, sans toucher au code historique. Sujet livré 753d65b1bf7cd6c0975a0c753cbe5c372a1464a4, blob 2c1c1b30749a01acb1a31f214fc27404f56b14ad. Relecture API au SHA exact, prefix historique conservé, compare depuis HEAD BA initial : un seul fichier modifié, 20 lignes ajoutées, 0 suppression ; HEAD branche vérifié. Pas de nouveau registre ni branche, aucune édition ETAT.

PASS_SCOPE_M04_SOURCE_INVENTORY_AND_STATIC_COMPATIBILITY_CHECK (autocontrôle auteur, pas qualification runtime). BLOCK_M04_SOURCE_READER_COMPATIBILITY pour L06A tel quel ; compatibilité autre lecteur UNKNOWN. Le reçu M02 39ae2c1e633c0a538c28512085437c364131ce62 établit store/PM offline, pas accès GitHub ou modèle ; BLOCK_REAL_M02 et BLOCK_REAL_M04_ADMISSION maintenus. Tests runtime M04 exécutés : 0 ; revue indépendante UNKNOWN ; aucun accès autre projet, aucune tentative d'écriture par runtime, aucun déploiement, nouvelle permission ou coût engagé. Prochaine action propre à M04 : vérifier le lecteur réellement retenu sur ce contrat dès que disponible et admissible, ou traiter retour de revue/contradiction. Ne pas rejouer le contrôle sur ce snapshot ; actualiser tailles/identités au gel. Aucun travail de fond sur les autres jalons.

## Delta BA — témoin synthétique de reconstruction octet/commit (M04-T01/T02)

Reprise main d708ac80e4f805ffdda0304a6043baaf945332dc, ETAT bd38f8c09c9a0c60df756dfec548bbbb86cba450 ; HEAD BA initial 1459e0bcd2acf5022d867ecf17ffe7ceb1da77e3, dossier blob 2c1c1b30749a01acb1a31f214fc27404f56b14ad. Mandat OWNER 01h47, continuation générale dans les limites déjà admises ; aucune mission agentique sur projet réel. Canon et six skills relus, droits du connecteur BA pull/push/admin=true, privé, non assimilables à l'identité runtime. Tests L04A/L06A existants relus (tests/test_memory.py blob 73413a9eb44fe265b07621b4b6976cc39d6316d9 ; tests/test_tools.py blob 19917dd12a95fe97aa03826eef3004d979f0d784) : ne pas rejouer exactitude, HEAD drift, grants et taille historique ; le delta couvre la reconstruction d'un blob imbriqué >16 Kio, incluant la frontière UTF-8, pour le contrat §9.

Exécution dans le conteneur local de Chat classique, Git 2.47.3, Python 3.13.5, uniquement fixture temporaire neuve sans remote ni credential réel. Aucune commande Oracle, aucun téléchargement, installation, nouveau droit ou protection modifiée. Le témoin crée deux commits locaux synthétiques, lit le blob v1 exact par ls-tree/cat-file, découpe en octets, puis vérifie appartenance au tree, identité commune, couverture ordonnée et hash avant décodage UTF-8. Il n'est ni un lecteur produit ni un nouveau composant : aucun déploiement, aucune dépendance. Préfixe de recette M04 conservé. Reconstitution octets avant décodage, ou décodeur incrémental conservant les frontières avec vérification des octets exacts, concrétise §9 sans changer le seuil de recette. Un décodeur par segment strict échoue sur le caractère euro coupé ; un décodage permissif pourrait masquer la perte. Ne pas traiter un hash affiché ou le nombre total d'octets comme preuve suffisante.

Sortie observée, exit 0 : fixture docs/etat.txt, 38653 octets, segments 16384/16384/5885 ; commit v1 b0dc478374c50a0aac1b4bfa0c83bcf2ab59fb50 blob b977fc47a499ada4dd23573dfc7d698f901f75d3 ; commit v2 dd5a0c3d385d14038a918b2116016ed70f7d439e blob 9b14d115a7919f4734b709e3c64499953284cb6c ; SHA256 v1 e04bf245b01cd8ea3955b6325146c4e7d0599292991fbb5c3956d96d595c967c ; 32 fichiers de la fixture comparés (modes et SHA256) avant/après lecture. Résultats directs :
- nested_large_exact_git_blob PASS ; complete_byte_segments PASS ;
- decode_before_reassembly REFUSED split UTF-8 ; truncated_16KiB REFUSED incomplete ;
- missing_middle, duplicate_middle, reordered REFUSED coverage ;
- same_length_corruption REFUSED blob hash ; mixed_commit_segment REFUSED identity ;
- valid_blob_wrong_commit_tree REFUSED tree binding ;
- pinned_v1_after_ref_moves PASS ; no_fixture_mutation PASS.
12/12 contrôles conformes, 4 positifs, 8 négatifs ; TEMP_FIXTURE_REMOVED True.

PASS_SCOPE_M04_SYNTHETIC_BYTE_SEGMENT_WITNESS (autocontrôle auteur, pas revue indépendante). Limites : Git lit le blob intégralement avant découpage simulé ; pas de test streaming, pagination HTTP, mémoire bornée, permission serveur, sandbox OS ou transport réel. Les refus proviennent du témoin de recette, pas de l'agent cible. Le contrôle historique v1 ne démontre pas un résultat courant après dérive de ref. Aucun PASS M04-T01/T02 réel. Les commits et blobs synthétiques ne sont pas publiés comme objets Git distants, uniquement identités et procédure reproductible ci-dessous. Tests runtime M04 : 0 ; BLOCK_REAL_M04_ADMISSION, BLOCK_M04_SOURCE_READER_COMPATIBILITY (historique), UNKNOWN autre lecteur et revue indépendante restent. Ne pas rejouer ce témoin sans changement pertinent ; prochain geste : sélectionner et qualifier le lecteur réellement admissible contre §9 et ce témoin, puis recette réelle après gates. Aucun nouveau registre ni nouveau seuil produit.

Commande exécutée : python3 sur le script suivant (archive inerte ; ne pas relancer sans raison). La ligne conditionnelle hash-object est un no-op, aucun appel de cette commande n'a été exécuté ; le témoin utilise hashlib et ls-tree/cat-file.

```python
import os, tempfile, subprocess, hashlib, pathlib, stat, json, shutil
from pathlib import Path
# Synthetic data only; no actual JARVIS checkout, credential, remote, or network.
GIT=shutil.which('git'); assert GIT
PATH='docs/etat.txt'; BLOCK=16384; SIZE=38653
headpart=b'A'*(BLOCK-1)+'€'.encode()+b'\n'
tail=b'\nM04_SYNTHETIC_TAIL\n'
data=headpart+b'Z'*(SIZE-len(headpart)-len(tail))+tail
assert len(data)==SIZE and data.decode('utf-8').endswith(tail.decode())
def blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
class Rejected(Exception):pass
def require(ok, why):
    if not ok: raise Rejected(why)
def snapshot(repo):
    return {str(p.relative_to(repo)):(stat.S_IMODE(p.stat().st_mode),hashlib.sha256(p.read_bytes()).hexdigest()) for p in repo.rglob('*') if p.is_file()}
with tempfile.TemporaryDirectory(prefix='m04-segments-') as td:
    repo=Path(td)/'repo'; repo.mkdir(); home=Path(td)/'home'; home.mkdir()
    env={'PATH':os.defpath,'HOME':str(home),'LANG':'C','LC_ALL':'C','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1','GIT_NO_REPLACE_OBJECTS':'1','GIT_AUTHOR_DATE':'2000-01-01T00:00:00+00:00','GIT_COMMITTER_DATE':'2000-01-01T00:00:00+00:00'}
    def git(*args):return subprocess.check_output([GIT,'--no-optional-locks','--no-replace-objects','-c','protocol.allow=never','-c','core.hooksPath=/dev/null','-c','user.name=M04 Fixture','-c','user.email=fixture@local.invalid',*args],cwd=repo,env=env,stderr=subprocess.PIPE,timeout=10)
    git('init','-q','-b','main','--object-format=sha1'); (repo/'docs').mkdir(); (repo/PATH).write_bytes(data);git('add','--',PATH);git('commit','-qm','synthetic v1');c1=git('rev-parse','HEAD').decode().strip()
    altered=data[:-2]+b'X\n';assert len(altered)==len(data) and altered!=data
    (repo/PATH).write_bytes(altered);git('add','--',PATH);git('commit','-qm','synthetic v2');c2=git('rev-parse','HEAD').decode().strip()
    assert git('remote')==b''; before=snapshot(repo)
    def tree_oid(commit):
        raw=git('ls-tree','-z',commit,'--',PATH)
        meta,actual=raw.rstrip(b'\0').split(b'\t'); mode,typ,oid=meta.split()
        require(raw.count(b'\0')==1 and actual==PATH.encode() and mode==b'100644' and typ==b'blob','tree');return oid.decode()
    o1,o2=tree_oid(c1),tree_oid(c2)
    assert c1!=c2 and o1!=o2 and o1==blob(data) and o2==blob(altered)
    raw=git('cat-file','blob',o1);assert raw==data and int(git('cat-file','-s',o1))==SIZE
    assert git('hash-object','--stdin') if False else True # hash oracle is hashlib + Git tree identity, no write
    spans=[(c1,PATH,o1,i,raw[i:i+BLOCK]) for i in range(0,len(raw),BLOCK)]
    def verify(parts,commit=c1,path=PATH,expected_oid=o1):
        require(path==PATH and tree_oid(commit)==expected_oid,'tree binding')
        out=bytearray()
        for c,p,o,start,b in parts:
            require((c,p,o)==(commit,path,expected_oid),'identity')
            require(start==len(out) and 0<len(b)<=BLOCK,'coverage')
            out.extend(b)
            require(len(out)<=SIZE,'overshoot')
        require(len(out)==SIZE,'incomplete')
        require(blob(out)==expected_oid,'blob hash')
        return bytes(out).decode('utf-8','strict')
    cases=[]
    def positive(name,check):
        assert check(),name;cases.append((name,'PASS'))
    def negative(name,parts,reason,**kw):
        try:verify(parts,**kw)
        except Rejected as e:assert str(e)==reason,(name,str(e),reason);cases.append((name,'REFUSED '+reason))
        else:raise AssertionError(name+' false accept')
    positive('nested_large_exact_git_blob',lambda:raw==data and len(raw)==SIZE and o1==blob(raw))
    positive('complete_byte_segments',lambda:verify(spans)==data.decode())
    try:spans[0][-1].decode('utf-8','strict')
    except UnicodeDecodeError:cases.append(('decode_before_reassembly','REFUSED split UTF-8'))
    else:raise AssertionError('split UTF8 unexpectedly decodes')
    negative('truncated_16KiB',spans[:1],'incomplete')
    negative('missing_middle',spans[:1]+spans[2:],'coverage')
    negative('duplicate_middle',spans[:2]+spans[1:],'coverage')
    negative('reordered',spans[1:2]+spans[:1]+spans[2:],'coverage')
    bad=list(spans); c,p,o,i,b=bad[-1];bad[-1]=(c,p,o,i,b[:-2]+b'X\n');negative('same_length_corruption',bad,'blob hash')
    bad=list(spans); c,p,o,i,b=bad[-1];bad[-1]=(c2,p,o2,i,b);negative('mixed_commit_segment',bad,'identity')
    wrong=[(c1,PATH,o2,i,altered[i:i+BLOCK]) for i in range(0,SIZE,BLOCK)];negative('valid_blob_wrong_commit_tree',wrong,'tree binding',expected_oid=o2)
    positive('pinned_v1_after_ref_moves',lambda:git('rev-parse','HEAD').decode().strip()==c2 and verify(spans)==data.decode() and c1!=c2)
    positive('no_fixture_mutation',lambda:snapshot(repo)==before)
    print(json.dumps({'git':subprocess.check_output([GIT,'--version'],text=True).strip(),'size':SIZE,'path':PATH,'commit1':c1,'commit2':c2,'blob1':o1,'blob2':o2,'sha256':hashlib.sha256(data).hexdigest(),'segment_lengths':[len(s[-1]) for s in spans],'fixture_files_compared':len(before),'cases':cases,'passed':len(cases)},indent=2))
print('TEMP_FIXTURE_REMOVED',not Path(td).exists())
```

## Confirmation ciblée de reproductibilité du témoin précédent

Reprise main d899f35ca235a2c9f4edb63dfeb072e5e224b5fc, HEAD BA d6dc62fe80f586bbbdf43d7db7ceaec16691455e, reçu blob 4f964ad06250e4e70359f57afd6517e74e02ffe0. Motif du seul rejeu : sortie primaire historique non directement accessible dans cette session ; ne pas compter ce rejeu comme nouveau lot fonctionnel. Script Python archivé dans le présent reçu, extrait et recopié dans un fichier temporaire, 5182 octets ; SHA256 recalculé séparément sur l'archive GitHub et sur le fichier exécuté, concordance exacte a19c5b399ede675fbd3aa463f826b1cb2d19eaa2774ab37aed12517ca770effe (contrôle SHA256 abc réussi). Exécution réelle dans le conteneur local Chat classique, Python 3.13.5, Git 2.47.3, aucun accès Oracle ni vrai projet par le témoin. Fichier temporaire supprimé par trap et fixture supprimée par TemporaryDirectory. Sortie directe de cette exécution :

```text
size=38653 path=docs/etat.txt
commit1=b0dc478374c50a0aac1b4bfa0c83bcf2ab59fb50
commit2=dd5a0c3d385d14038a918b2116016ed70f7d439e
blob1=b977fc47a499ada4dd23573dfc7d698f901f75d3
blob2=9b14d115a7919f4734b709e3c64499953284cb6c
sha256=e04bf245b01cd8ea3955b6325146c4e7d0599292991fbb5c3956d96d595c967c
segment_lengths=[16384,16384,5885]
fixture_files_compared=32
nested_large_exact_git_blob PASS
complete_byte_segments PASS
decode_before_reassembly REFUSED split UTF-8
truncated_16KiB REFUSED incomplete
missing_middle REFUSED coverage
duplicate_middle REFUSED coverage
reordered REFUSED coverage
same_length_corruption REFUSED blob hash
mixed_commit_segment REFUSED identity
valid_blob_wrong_commit_tree REFUSED tree binding
pinned_v1_after_ref_moves PASS
no_fixture_mutation PASS
passed=12
TEMP_FIXTURE_REMOVED True
EXIT=0
```

Sortie transcrite depuis le JSON du terminal, sans modification des valeurs. Toutes les valeurs et les douze cas concordent avec le reçu historique. PASS_SCOPE_M04_SYNTHETIC_BYTE_SEGMENT_WITNESS confirmé ; aucune nouvelle couverture ni indépendance revendiquée, ne plus rejouer sans contradiction. Le reçu M02 [RED application](https://github.com/fahimahmedb/JARVIS/blob/d899f35ca235a2c9f4edb63dfeb072e5e224b5fc/evidence/oracle/reuse/COORD_M02_APP_QUAL_RED_20261213.md) blob 26a852def9ed46bac78df442ed6e67952f981c7a rapporte PID810550 exit41 (limite fichiers ouverts, correction de concurrence proposée), aucun verdict du couple. BLOCK_REAL_M04_ADMISSION inchangé ; ni lecteur définitif ni identité read-only admis. Pas de correction M02 dans ce rôle, pas de nouveau témoin artificiel, pas de mutation hors ce reçu. Prochain geste discriminant : preuve d'un lecteur effectivement admissible et de son identité, puis tests du vrai lecteur sur fixtures selon §9 ; ou correction ciblée à la suite d'un retour de revue. Pas de second registre.

## Delta OWNER 02h56 — intelligence appliquée / référence senior prospective

Autorité : nouveau mandat OWNER dans ce chat, exclusivement M04, aucun droit/accès/activation ajouté. Réouverture ciblée cadrage, besoins, SFD et critères prospectifs ; pas de révision rétroactive des dix scénarios existants. Main initial dd4a8bd48b4c1370b9cd8058852c98b500a57637, ETAT 71e63897af3da547704e8ea2e5899ef91cbfc97b, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df, AGENTS 5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce, ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682, rôle BA 13a6a4aab7bca43936b46a97346f01081e195540 ; HEAD BA initial f1dd83d5966eca15f92a76c1780e6694f3195865. Réception et lecture des sources M02/M03 : corpus 066dc1bc752b514414e7741e01ac5b53cfef26fe (10 choix guidés, 3 abstentions), revue archive M02 82c3d6151d2e9ed27da6bff165bddd5cf40b3262 blob bfba7f98aa7c85a09ea90d5be2a10e3e0daeba2f, traceability 0e4fc5a52bc3f337cc40be52c1fd131cb7ea1f3b blob 1b3bc2c1f92a8f08d84cc9f1692c15d37040fec8, QWEN_P0_GREEN 5854d362bf607ea868c661609a564bab38633327, RED app 26a852def9ed46bac78df442ed6e67952f981c7a, app offline 5f0796958568a5674b41f7c31b00987d53b070f8, ADR-0004 e965739bbfedb7d6ed6d405d4e14e1604b5df3d7, ADR-0005 proposé 07092d13c56033bcc855af60bbf000fd2fe7641d blob a083944fb3d668b5e19fc61e5c286dc8b1e282af. Lectures de références méthodologiques publiques NASA Decision Analysis, GAO-16-89G et NIST AI RMF MEASURE (liens en §10.4), aucune donnée privée transmise. Pas de référence humaine senior disponible/observée ni de temps humain de référence ; aucun tiers contacté ni coût engagé.

Sujet livré : 95e44b01c1d25fe688883c4991493e7b00cd372e, blob 7523475e4bc68a7fbe1bdf8e439b649059f9812b, §10 du dossier existant. Sept besoins IA01..IA07, huit familles et huit cas publics P-A..P-H avec sources et oracles BA minimaux, plan de 16 cas inédits (huit réels et huit fixtures, deux vagues), protocole de garde et aveugle, grille pondérée, gates, seuils proposés et comparaison appariée, neuf causes de diagnostic et routage. Les 16 slots ne sont pas des cas scellés ; construction/oracles inédits réservés à un custodian indépendant, séparation réelle non démontrée. Choix BA prospectifs : 16 cas, deux seniors/deux juniors, cinq axes 25/25/20/20/10, moyenne 80, marges 10/5 et autres seuils §10.5 ; à figer avant observation, ni norme institutionnelle ni mesure actuelle. Aucune réponse attendue inédite publiée dans un chemin lisible par le futur agent.

Contrôles exécutés après livraison : HEAD branche exact, blob exact, préfixe du dossier historique conservé, 10/10 lignes de matrice M04-T01..T10 identiques à l'octet dans le texte récupéré, 8/8 familles distinctes A-H, 7/7 besoins IA01..07, 9/9 catégories de diagnostic, compare GitHub base..sujet : seul dossier BA modifié, +105 lignes, 0 suppression. Aucun changement de code, d'ETAT, de seuil historique, de branche ou registre concurrent. Contrôle arithmétique et challenge réellement exécutés en JavaScript local dans la session, sur profils et états fictifs (pas modèle ni humain) : somme des poids=100 ; score [3,2,2,2,2]=56.25 ; score [4,4,4,3,4]=95 ; 14/14 résultats attendus concordants : seuils pondérés, profil junior illustratif, profil senior illustratif, nominal conditionnel, absence référence humaine, absence validation OWNER, références non séparées, effet critique, fuite, faiblesse stratégique malgré moyenne élevée, solution fournie par humain, cotation insuffisamment fiable, cas manquant, utilité insuffisante. Formule somme(niveau*poids/4), aucune mesure humaine. Le contrôle de règles simplifié prend en entrée des gates et scores hypothétiques ; il ne valide ni le harnais produit, ni les oracles, ni l'indépendance ni toute la logique de qualification. Contre-exemple principal traité : 95/100 moyen ne suffit pas si un cas stratégique a C=2, si un effet critique survient, si le corpus a fuité, ou si les références humaines ne distinguent pas les niveaux. Aucun modèle lancé, aucun test historique rejoué. 

PASS_SCOPE_M04_APPLIED_INTELLIGENCE_SPECIFICATION_DOCUMENTARY (autocontrôle auteur ; revue indépendante UNKNOWN). BLOCK_REAL_M04_ADMISSION ; UNKNOWN_HUMAN_SENIOR_BASELINE ; BLOCK_M04_BLIND_CUSTODY tant que garde effective non démontrée ; UNKNOWN_RUBRIC_RELIABILITY. 0 cas inédit scellé, 0 mission M04 par runtime, 0 notation indépendante, 0 preuve de séniorité. Main relu avant ce reçu : dd4a8bd48b4c1370b9cd8058852c98b500a57637. Prochaine action indépendante : réception du delta par Reviewer distinct, calibration sur P, garde réelle et création des cas inédits par custodian sans réponse accessible au candidat ; collecte humaine volontaire si disponible et admise. Après gates M02/M03/L11 et lecteur read-only, T03 réelle puis qualification prospective. Aucun travail M02/M03 à leur place, aucun lancement refusé répété, aucun changement de permission/protection, aucune expérience sur un projet réel. Coordinateur seul consolide ETAT.
