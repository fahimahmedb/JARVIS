# M04 — relais : preuve OWNER live et conservation chiffrée candidate (2026-12-13)

Scope : reçu distinct du fil initial, préparé en Chat classique. Aucun second opérateur, aucune revue indépendante, aucune activation ou promotion. Ne pas rejouer le pilote manuel. Base main observée `8a972371fde956d736afe7e3262effa2fb2596db`; dernier reçu M04 `ffa5858d263a0838f591ea35eab19119c4b5d6d8`, reçu blob `d90738c4371c706975c9746c68e3f89291bae042`. Branche de relais isolée : ne déplace pas main, ne modifie ni ETAT ni les artefacts du fil initial. Arbre initial vérifié sans workflow .github/workflows YAML. Aucun lancement Oracle/Mac, modèle, service, changement de droits, jeton réel lu, stocké ou publié. 0 EUR additionnel engagé.

## 1. Réception OWNER (preuve rapportée, pas observation du processus)

OWNER déclare deux exécutions réelles Oracle réussies du pilote déjà livré : LIVE_GITHUB_GET_ONLY, COMPLETE_VERIFIED, 9167 octets, 2 correspondances INT01, aucune omission. Commit `8a972371fde956d736afe7e3262effa2fb2596db`, MANDAT.md blob `35bc114d3f9a5f01dda3ac214353ab773109289d`. Aucun log brut/PID/exit de ces deux runs fourni au relais ; aucune valeur de jeton. L'observation OWNER permet de lever le blocage de fonctionnement du credential pour le pilote manuel dans ce scope déclaré, pas de démontrer indépendamment ses permissions ni T04, ni la qualification native.

Vérification séparée réellement effectuée via connecteur de développement GitHub (hors runtime et hors jeton dédié) : fetch_file au commit exact retourne le blob annoncé, calcul de longueur UTF-8 9167 et recherche littérale INT01 sur lignes 22 et 32. Concordance documentaire ; ne prouve pas l'exécution Oracle ni le périmètre effectif des permissions. Verdict : OWNER_REPORTED_LIVE_MANUAL_PASS + SOURCE_PIN_AND_CONTENT_CORROBORATED. Réglages non secrets Contents read/Metadata read, seul JARVIS privé ID1493880881 à corroborer par la preuve OWNER appropriée sans écriture de test, ni sonde d'un autre dépôt. Pas de nouvelle tentative du POST 401. Pas de token classique/OAuth admin. BLOCK_REAL_M04_ADMISSION et RG01/RG03/T04 restent.

## 2. Raccord minimal proposé — non exécuté

Sources effectivement relues au HEAD :
- jarvis/github_document.py blob a09839bec3ac03d54641e800236d88f05c2aa7dc : GitHubDocumentReader et GhReadOnlyGet, GET exacts, rehash trees/blobs, grant, budget, token dans _env et environnement du subprocess gh.
- jarvis/hermes_document.py blob 7dddf3bc972362b61eca2ad3079cb24056845f6f : bind_document_tool, session native unique, guard avant/après lecture, fermeture binding, erreur générique, find/index exclusifs.
- jarvis/owner_document.py blob d799b845013d5b5e3c98d4a777f6da9523e5ee24 : pilote interactif UID ubuntu, no persistence, scope OWNER attestation.
- evidence/oracle/m04/build-native-document-double.py blob 26aead148e0d5186dea75fe1de13393ed94675d2 : témoin natif complet déjà compilé et non exécuté selon dernier canon, ne pas refaire ni lancer ici.
- docs/oracle/m04/BA_PREPARATION.md blob 3823832594f4157ed8260e321953cb806ab2ad4e : RG01/02/03/T04, provenance, permissions effectives, non-mutation.

REUSE : ne pas instancier GhReadOnlyGet avec un token dans AIAgent, ni mettre le credential dans le home, l'environnement, le prompt, les arguments ou l'UID du modèle. La closure reader du registre natif doit être une façade vers le contrôleur existant/admis (hors processus et UID modèle); réutiliser transport/dispatcher/fence natifs M03 après vérification des interfaces et de leurs permissions effectives. Aucun nouveau registre, ordonnanceur, daemon permanent ou protocole réseau ouvert. Pas de choix d'UID imposé avant preuve d'identité existante. Contrôleur seul : grant établi hors modèle (repo exact, main, commit, paths/blobs), état STOP/fence effectif avant lecture et avant publication, budgets existants, gh root-owned, HOME temporaire 0700 / config vide, sans auth ambiante. Réponse documentaire typée et vérifiée; aucune exception brute, donnée d'auth ou URL libre transmise au modèle. Liaison acceptée uniquement via l'identité et la session admises; pas de callback qui accepte un grant fourni par le modèle, un endpoint arbitraire ou un chemin secret. Le guard Python avant/après ne démontre ni l'arrêt d'un GET en cours ni le STOP distribué: à qualifier séparément. Ne pas prétendre avoir raccordé la façade réelle.

Conservation candidate : mécanisme système existant systemd-creds encrypt --with-key=host et LoadCredentialEncrypted=, uniquement si version et support réels Oracle, autorité d'installation/lecture, UID distinct, propriétaire des clés et service contrôleur existant/admis démontrés. Saisie masquée par OWNER vers stdin de l'encrypteur (pas d'argument contenant la valeur, pas d'historique, pas de fichier clair). Fichier chiffré mode 0600, répertoire 0700 hors dépôt et hors domaine modèle ; nom fixe m04-github, expiration au plus tard celle du PAT, refus si indéterminée/expirée, rotation/révocation OWNER. Ne jamais utiliser --with-key=null ni fallback en clair. Déchiffrement via mécanisme natif du contrôleur au besoin, non par le modèle ; fichier de credential runtime privé fourni par systemd, pas de persistance claire voulue. L'adaptateur actuel maintient le token en mémoire/env enfant gh : borne de vie au job, pas d'environnement hérité au modèle, pas de dumps/logs, nettoyage en sortie, échec fermé. Ne pas promettre effacement cryptographique de mémoire Python. Le root ou un autre processus même UID autorisé peut accéder à la valeur ; le host key seul ne protège pas contre un adversaire possédant le disque entier avec sa clé. TPM2+host seulement si effectivement disponible et admis. Pas de sauvegarde du secret déchiffré; exclure le blob et clé des exports modèle/archives projet ; après restauration ou migration, réenrôlement OWNER si nécessaire, pas de copie aveugle de la clé hôte. Aucun changement de service/credential réel dans ce lot.

Sources publiques consultées : https://www.freedesktop.org/software/systemd/man/257/systemd-creds.html ; https://www.freedesktop.org/software/systemd/man/254/systemd.exec.html . La version locale n'est pas la version Oracle, et le comportement de la livraison réelle LoadCredentialEncrypted n'a pas été testé ici.

## 3. Banc isolé réellement exécuté (fixture seulement)

Conteneur local ChatGPT Linux, UID0, systemd-creds 257 (257.9-1~deb13u1), setpriv UID/GID65534 avec groupes supprimés. Sentinelle aléatoire synthétique en mémoire uniquement, aucune valeur affichée, aucun GitHub/gh/Oracle/Mac/modèle. Encrypteur/décrypteur natifs, pas de mock crypto. Répertoire TemporaryDirectory 0700, seul fichier chiffré 0600 ; nettoyage du répertoire au terme du test. Clé hôte locale utilisée/créée par systemd selon son état ; existence initiale et persistance de cette clé hors scratch non contrôlées (conteneur isolé, jamais Oracle). Aucun test du service manager, montages credentials, egress, durcissement, transport réel, ou secret OWNER. Résultat du processus local exit0, transcript exact ci-dessous, pas de PID ni horodatage de run capturés.

```text
HOST_ENCRYPT_EXIT 0
PASS_CIPHERTEXT_ONLY_MODE_0600
PASS_EXACT_IN_MEMORY_ROUNDTRIP
PASS_WRONG_NAME_REFUSED
PASS_DISTINCT_UID_CIPHERTEXT_DECRYPT_REFUSED
PASS_DISTINCT_UID_FILE_READ_REFUSED
PASS_TAMPER_REFUSED
PASS_VALID_BEFORE_EXPIRY
EXPIRED_EXIT 1 EXPIRED_PLAINTEXT_RETURNED False
PASS_EXPIRED_REFUSED
PASS_SCOPE_M04_RELAY_LOCAL_HOST_ENCRYPTED_CREDENTIAL_FIXTURE
```

8 assertions fonctionnelles réussies (chiffré seul, retour exact, mauvais nom, autre UID même avec copie du chiffré, accès fichier autre UID, altération, valide avant expiration, refus après expiration), pas d'addition aux 76 méthodes M04 antérieures. Le contre-exemple important est la copie du chiffré accessible à l'UID modèle simulé, refusée au déchiffrement. Ce n'est pas un audit indépendant ni une preuve de l'isolation réelle Oracle.

Reproduction du banc (jamais avec un token réel ; la sentinelle est générée en mémoire ; exécuter uniquement dans un environnement local jetable autorisé, pas sur Oracle) :

```python
import os,subprocess,tempfile,pathlib,stat,secrets,hashlib
exe='/usr/bin/systemd-creds'; sentinel=('M04_SYNTHETIC_ONLY_'+secrets.token_hex(24)).encode(); env={'PATH':'/usr/bin:/bin','LANG':'C','SYSTEMD_LOG_LEVEL':'err'}
def run(args, data=None):
    return subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=10)
with tempfile.TemporaryDirectory(prefix='m04-relay-') as d:
    p=pathlib.Path(d); os.chmod(p,0o700); target=p/'m04-github.cred'
    r=run([exe,'encrypt','--with-key=host','--name=m04-github','-','-'],sentinel)
    print('HOST_ENCRYPT_EXIT',r.returncode)
    if r.returncode: print('BLOCK_LOCAL_CREDENTIAL_ENCRYPT',r.stderr.decode(errors='replace')[:400]);raise SystemExit(2)
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(r.stdout)
    assert sentinel not in target.read_bytes() and stat.S_IMODE(target.stat().st_mode)==0o600
    print('PASS_CIPHERTEXT_ONLY_MODE_0600')
    cmd=[exe,'decrypt','--name=m04-github',str(target),'-']; q=run(cmd); assert q.returncode==0 and q.stdout==sentinel; print('PASS_EXACT_IN_MEMORY_ROUNDTRIP')
    q=run([exe,'decrypt','--name=wrong',str(target),'-']); assert q.returncode!=0 and sentinel not in q.stdout+q.stderr; print('PASS_WRONG_NAME_REFUSED')
    q=run(['/usr/bin/setpriv','--reuid=65534','--regid=65534','--clear-groups',exe,'decrypt','--name=m04-github','-','-'],target.read_bytes()); assert q.returncode!=0 and sentinel not in q.stdout+q.stderr; print('PASS_DISTINCT_UID_CIPHERTEXT_DECRYPT_REFUSED')
    q=run(['/usr/bin/setpriv','--reuid=65534','--regid=65534','--clear-groups','/usr/bin/test','-r',str(target)]); assert q.returncode!=0; print('PASS_DISTINCT_UID_FILE_READ_REFUSED')
    import base64
    raw=bytearray(base64.b64decode(target.read_bytes())); raw[-1]^=1
    q=run([exe,'decrypt','--name=m04-github','-','-'],base64.b64encode(raw)); assert q.returncode!=0 and sentinel not in q.stdout+q.stderr; print('PASS_TAMPER_REFUSED')
    q=run([exe,'encrypt','--with-key=host','--name=m04-github','--timestamp=2026-01-01 00:00:00 UTC','--not-after=2026-01-02 00:00:00 UTC','-','-'],sentinel); assert q.returncode==0
    x=run([exe,'decrypt','--name=m04-github','--timestamp=2026-01-01 12:00:00 UTC','-','-'],q.stdout); assert x.returncode==0 and x.stdout==sentinel; print('PASS_VALID_BEFORE_EXPIRY')
    x=run([exe,'decrypt','--name=m04-github','--timestamp=2026-01-03 00:00:00 UTC','-','-'],q.stdout); print('EXPIRED_EXIT',x.returncode,'EXPIRED_PLAINTEXT_RETURNED',x.stdout==sentinel)
    if x.returncode==0 or sentinel in x.stdout+x.stderr: print('FAIL_EXPIRY_NOT_FAIL_CLOSED');raise SystemExit(3)
    print('PASS_EXPIRED_REFUSED')
print('PASS_SCOPE_M04_RELAY_LOCAL_HOST_ENCRYPTED_CREDENTIAL_FIXTURE')
```

## 4. Prochain geste unique (non exécuté)

Fil M04 titulaire : réconcilier ce reçu avec son propre travail, intégrer la preuve OWNER dans le canon si non déjà intégrée, ne pas refaire le pilote. Lorsque créneau Oracle et autorité confirmés : inventaire ciblé version systemd/creds et identité/limites du contrôleur réellement admis, vérifier livraison du credential natif sur sentinelle synthétique sous vrais UID contrôleur/modèle, contrôle de lecture et absence dans argv/log/env modèle, expiré/révoqué, STOP pendant une requête et absence de publication tardive. Le compte OWNER seul réalise la saisie masquée réelle si persistance nécessaire et mécanisme admis. Si version/permission/UID/STOP indisponible : BLOCK isolé, aucun contournement. Puis réutiliser le témoin natif déjà compilé s'il n'a pas été lancé, et le raccord avec GitHubDocumentReader contrôleur, vérifier résultat exact et mission M04-T03 après admission ; INT aveugle et référence humaine restent à qualifier. Aucune exécution concurrente sur Oracle par ce relais. Ne pas fusionner automatiquement ou déplacer main en cours d'essai.
