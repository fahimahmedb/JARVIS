# M06 — Citations D04 dans le périmètre exact de la tentative M03

17 décembre 2026 · **Trois citations vérifiées sur fixture, aucun crédit de mission.** Le nouveau HEAD local est `98c75a6fc237ce70d589f29ca2c8e6904d03697b`. Il ne s'agit pas de l'ancien sujet fictif à quarante « 1 », ni d'un SHA du dépôt GitHub.

[Témoin exact](consume_vector.py) · [Terminal](terminal.log) · [Preuve à reprendre](proof.json) · [Octets d'entrée](sources.json) · [Empreintes](SHA256SUMS).

## Éléments primaires

- Le [lot M03 b058db6](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/RECEIPT.md#L7-L28) arrête son vrai Store synthétique à `SUBMITTED → LEASED → D04_FIXTURE_BUNDLE_BOUND → BLOCK` : un seul bail, zéro reçu, pas de `finish`. C'est **le périmètre observé de M03**, pas un résultat produit par M06. Relecture sans rejeu : dix blobs, neuf SHA-256 du manifeste, postimage de proposition `5ab66c564fd71b944480cef04347ce8340cb8736` reconstituée, 17/17 dans le terminal final. Le JSON canonique extrait du terminal et le fichier de vecteur représentent exactement la même valeur (SHA-256 du canon : `de05d6ba723f70cf07611b3cc9a3e5a1ec2a0aae11034fd80fa56268394e6741`).
- Ce témoin reprend séparément l'[intégrité du vecteur](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json), les fonctions exactes M03 `verify_description`, `Bound` et `LeaseScope.is_running`, la [projection M04 sélectionnée](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py#L26-L88) et le [vérificateur M06](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/tools/m06_l10_native_find_dev.py#L31-L105). CPython 3.13.5, `-I -S -B -c <octets du témoin> --stdin`, retour 0 ; contrôle de 17 blobs avant et après. Les modules sont exécutés en mémoire. Les fonctions de citation sont celles des sources épinglées ; les fichiers en amont et le contexte d'autorité sont des doubles locaux. Aucun vrai Store, transport, registre Hermes, modèle ou runtime n'est lancé ici. La postimage M03 sert au contrat DEV seulement, pas au chemin produit.
- Trois groupes de requêtes et trois citations distingués par identité de chemin, dont deux documents aux mêmes octets. La preuve lie requête ordonnée par chemin, SHA-256 des octets et des réponses (brute et canonique), citation, projet, tâche, HEAD, version, enveloppe et nom/génération du bail décrit. Portée `BOUND_TEXT_ONLY`, modèle limité aux extraits, affirmation `UNKNOWN`, aucun droit. La relecture d'une preuve déjà observée ne réautorise rien.

## Résultat discriminant

- Le même digest de requête et les mêmes deux blobs qu'au premier D04 **ne transportent pas** les anciennes citations, l'ancien bail ou l'ancien résultat. Le HEAD, le digest d'enveloppe et le contexte de tentative changent ; les trois nouvelles citations ont chacune une empreinte distincte de l'ancienne. Substitution d'une citation A derrière B refusée, et refus également de substituer le lot entier par l'ancien reçu.
- **Onze refus observés** au niveau du consommateur : double export, ancien sujet, citation d'un autre chemin, dérive d'objectif alors que le bail reste déclaré actif, tentative de reprendre après cette dérive, HEAD changé malgré un bail déclaré actif, autorité indisponible, événement durable simulé changé, STOP après les trois vérifications mais avant export, recherches modifiées, et lot de six recherches envoyé à une opération qui en accepte quatre. Pas d'export partiel sur un refus ; les preuves intermédiaires sont calculées sans changement d'état externe.
- **Limite de contrat à traiter avant généralisation :** la proposition M03 accepte six recherches sur un même chemin, tandis que `find_many` M04 n'en accepte que quatre par appel. Le vecteur D04 en transmet deux. Ne pas tronquer ; refuser le format non pris en charge avant le seul claim, à moins de documenter et vérifier le découpage en sous-requêtes ordonnées. Les limites permanentes du produit et les critères de clôture ne sont pas modifiés par ce témoin.

## Critère de reprise

Le bail seul n'est pas le garde composite. Au point de lecture, d'émission puis de crédit, le contrôleur devra revalider séparément l'autorité d'origine et sa version, le HEAD, l'identité de provenance, le bail, l'événement et les effets encore inconnus. Le bail local n'est jamais réutilisé après le BLOCK du lot M03. Une nouvelle exécution isolée et admise est nécessaire pour observer la garde composite et la preuve M06 **avant** un achèvement dans la même tentative ; ce résultat n'atteste ni une transaction commune ni une mission exécutée. Ne pas brancher ce témoin dans le chemin par défaut, ne pas s'auto-valider. C2 STOP, N4/N5 BLOCK et R09 PARK restent inchangés.

## Reproduction hors ligne

Prérequis : un dépôt local contenant déjà les objets de [sources.json](sources.json). Depuis sa racine, la commande suivante fournit au script les mêmes sources, dans l'ordre des quatre paquets du terminal. Ce mode de lecture des objets ne lance ni service ni réseau ; l'exécution observée a utilisé les mêmes octets lus via GitHub.

```sh
D=evidence/dot/m06-assurance-continuation-20261217
(cd "$D" && sha256sum -c SHA256SUMS)
python3 -I -S -B - "$D/sources.json" <<'PY' | python3 -I -S -B "$D/consume_vector.py" --stdin
import base64,json,os,pathlib,subprocess,sys,zlib
items=list(json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")).items())
env={"PATH":os.defpath,"GIT_NO_LAZY_FETCH":"1","GIT_OPTIONAL_LOCKS":"0","GIT_TERMINAL_PROMPT":"0"}
for i in range(0,len(items),5):
    group={}
    for name,(rev,path,blob) in items[i:i+5]:
        group[name]=subprocess.check_output(
            ["git","--no-replace-objects","-c","protocol.allow=never","cat-file","blob",rev+":"+path],
            env=env,timeout=10).decode("utf-8")
    print(base64.b64encode(zlib.compress(json.dumps(group,ensure_ascii=False).encode(),9)).decode())
PY
```

Pas de promotion, de test R09, d’effet Dott, Oracle, iPhone ou projet réel. L'identité GitHub du commit ne prouve pas l'instance ou le niveau d'effort employé.
