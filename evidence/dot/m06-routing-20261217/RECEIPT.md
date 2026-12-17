# M06 · Routage des six rôles et citations D04-v1

17 décembre 2026 · DEV hors effet. **Registre cohérent ; bascule Dott non vérifiée.** Sur trois documents synthétiques, les trois citations se rattachent aux chemins attendus. Le reçu de citation seul ne garantit pas la requête intégrale.

## 1. Registre, puis simulation séparée

La [PR 126](https://github.com/fahimahmedb/JARVIS/pull/126) était ouverte en brouillon au [SHA 282082a](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/README.md#L5-L20). Sa [règle de bascule](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/AGENTS.md#L65-L78) n'est pas une activation. [main f4c015a](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/AGENTS.md#L88) contient toujours dix cibles. Y compter seulement les lignes M0x donne déjà six : ce compteur ne discrimine pas les organisations. Le [contrôle existant](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/tools/check_governance.py#L14-L18) vérifie neuf profils historiques et des fichiers, pas la tournée.

- [Vérificateur](routing.cjs), [15 entrées épinglées](routing-inputs.json), [résultat](routing.json). Lecture de fichiers GitHub aux SHA explicites ; confrontation des identifiants de blobs aux deux arbres Git. Exécution de la fonction `check(read)` dans V8, avec les textes déjà chargés par SHA. Contrôle syntaxique Node séparé ; le mode CLI Git n’est pas le mode observé.
- Six fiches distinctes, ordre M01→M02→M03→M04→M05→M06→M01. Dix noms historiques couverts une fois. Ingénieur transverse → M01, R08 → M04, R07 → M05, R09 → M06 ; ces noms rapprochent un ancien dossier, ils ne sont pas des cibles. Ancienne base et cinq mutations de données écartées : doublon, héritage erroné, mauvais bouclage, discordance AGENTS et cible supplémentaire.
- **55 scénarios synthétiques**, pas 55 observations de Dott. Instantanés fictifs : collisions de titulaires ou lots, alias actifs, inconnu, STOP local et général, réception ambiguë, réservation OWNER, indisponibilité, reprise unique sous conditions, suspension manuelle et seuil de 60 s. Une première version du témoin laissait repasser un lot ambigu quand une ligne « idle » suivait ; le modèle final traite les empêchements avant la sélection quel que soit l'ordre. Cela corrige le témoin, pas un défaut observé de Dott. Un lot fourni au modèle est supposé déjà identifié et délimité ; aucune acquisition de verrou ni vérification d’identité physique.
- **Prochain geste :** après admission propre, contrôler le routage réel hors effet sur le SHA alors actif, réconcilier les anciens effets et exclure les voies incompatibles. Observer ensuite une tournée distincte, en séparant cible, réception, lancement et résultat. Aucune relance sur état incertain. Le présent contrôle ne remplace ni cette autorisation ni ces deux observations.

## 2. D04-v1 · exécution Python, données fictives

[Témoin exact](m06_d04.py) · [stdout](d04.log) · [rapprochement des sorties](d04-handoff.json) · [empreintes](SHA256SUMS).

- CPython 3.13.5, `-I -S -B`, code exact passé à `-c`, mode `--stdin`, retour 0. Douze blobs vérifiés avant/après. Cinq modules de [M04 sélectionné](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py#L47-L88), [vérificateur M06](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/tools/m06_l10_native_find_dev.py#L31-L105) et six dépendances. Modules chargés depuis les octets épinglés ; lecture du manifeste et chargement du script de citation via fichiers virtuels en mémoire. Garde de fraîcheur et données simulées, pas de registre Hermes, de vrai bail, de modèle, d'Oracle ou de transport. Les deux paquets contiennent les six premières puis les six dernières entrées du dictionnaire pins en JSON UTF-8 compressé zlib + Base64, une ligne par paquet.
- Trois chemins, deux blobs, cinq pages entrelacées. Trois citations de trois mots vérifiées sur pages complètes, chacune avec son chemin et son URI propres. Huit refus observés : pages A pour B, réponse A pour B, recherches A renommées B, ordre inversé, littéral absent, B incomplet, garde révoquée, faux zéro. La forme accepte le faux zéro, mais le calcul sur les pages le refuse. Portée : texte lié, modèle limité aux extraits, affirmation UNKNOWN, aucune autorité.
- **Limite observée :** si la liste attendue et la réponse sont toutes deux remplacées par une autre paire cohérente, la citation de « alpha shared proof » pour B reste strictement la même malgré une deuxième requête différente. C'est une limite du reçu isolé, pas un échec du contrat qui exige la requête originale du contrôleur. Conserver cette liste ordonnée et son empreinte dans l'enveloppe d'origine ; ne pas la reconstruire à partir de la citation ou de la réponse. Joindre tâche, génération, enveloppe, chemin, versions, réponse et citation avant clôture sous autorité actuelle.
- Les trois SHA-256 canoniques correspondent au [terminal M04](https://github.com/fahimahmedb/JARVIS/blob/1ec00377396180782e5871f97a9a45653ecaed1d/evidence/dot/m04-d04-v1-20261217/terminal.log#L1-L5) et aux [flux M05](https://github.com/fahimahmedb/JARVIS/blob/b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7/evidence/dot/m04-m05-consumer-20261217/RECEIPT.md#L25-L45). Relecture M05 sans rejeu : dix blobs, neuf SHA-256 du manifeste et les trois chaînes brutes producteur/lecteur concordent. Les empreintes de flux bruts et de JSON canonique trié sont distinctes. Les champs enveloppe/bail du fichier de rapprochement proviennent du terminal M04, pas d'un bail détenu par M06 ; ce rapprochement entre exécutions ne prouve pas une transaction commune ni une intégration.

## Reproduction locale facultative

Révisions déjà disponibles localement, sans téléchargement. Depuis la racine du dépôt, avec Node récent, Python 3.13.5 et git ; ces entrées CLI de commodité ne sont pas les transporteurs utilisés pour les exécutions ci-dessus :

```sh
D=evidence/dot/m06-routing-20261217
(cd "$D" && sha256sum -c SHA256SUMS)
node "$D/routing.cjs"
python3 -I -S -B - "$D/m06_d04.py" <<'PY' | python3 -I -S -B "$D/m06_d04.py" --stdin
import ast,base64,json,pathlib,subprocess,sys,zlib
code=pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
pins=ast.literal_eval(next(l for l in code.splitlines() if l.startswith("pins = dict("))[12:-1])
for group in [pins[:6],pins[6:]]:
    packet={}
    for path,oid in group:
        packet[path]=subprocess.check_output(["git","--no-replace-objects","-c","protocol.allow=never","cat-file","blob",oid]).decode("utf-8")
    print(base64.b64encode(zlib.compress(json.dumps(packet,ensure_ascii=False).encode(),9)).decode())
PY
```

Pas de revue d'identité indépendante déduite d'un compte GitHub, de promotion, de modification produit ou d'activation. R09 et F24 réel PARK, C2 STOP/NON_EXECUTED, N4/N5 BLOCK. Première suite utile : témoin commun exact de requête et de citation sous le bail M03 effectivement admis, pas un benchmark.
