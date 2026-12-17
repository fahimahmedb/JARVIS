# M06 — distinguer absence littérale vérifiée et absence de vérification

Vérificateur DEV séparé. Il ne modifie pas la voie M03 qui exige une citation
positive par pièce et ne ferme aucune tâche. Ce témoin accepte un plan de
lecture M04 déjà épinglé, un sujet d’observation du contrôleur déjà épinglé,
puis toutes les pages déjà autorisées de **la même pièce**. Il ne lance pas
la lecture et ne crée ni signature ni permission.

~~~python
proof = observe(
    plan_bytes, expected_plan_sha256=plan_pin,
    subject_raw=subject_bytes, expected_subject_sha256=subject_pin,
    pages=already_authorized_complete_pages,
)
~~~

`subject_bytes` est le JSON de schéma
`JARVIS-M06-LITERAL-OBSERVATION-SUBJECT/1` et contient exactement : `schema`,
`plan_sha256`, `project`, `commit`, `mode`, `attempt_id`, `path`, `blob`,
`source_sha256`, `query`. Le contrôleur fixe ces valeurs indépendamment :
elles doivent correspondre à une demande et à une tentative déjà choisies.
Un digest ne signe pas un auteur. Ne pas construire le sujet à partir de la
conclusion du lecteur ou considérer ce fichier comme une autorisation de service.

- `LITERAL_NO_MATCH_FULL_COVERAGE` : terme réellement demandé et absent des
  lignes LF de la totalité du document exact. **Pas** une assertion métier.
- `LITERAL_MATCH_PRESENT` : au moins une ligne correspond dans ce document.
  Un mot coupé entre deux pages, mais sur la même ligne, est encore trouvé.
- Une page manquante, en double, hors ordre, une autre pièce ou version,
  un autre sujet, une autre tentative sous le même pin ou un terme non
  demandé sont refusés. Aucun reçu négatif n’est émis dans ces cas.
- La recherche est sensible à la casse, aux accents et à la forme Unicode.
  LF délimite les lignes ; un séparateur Unicode différent ne crée pas une
  ligne. Une correspondance sur une ligne CRLF compte comme une ligne LF.

La sortie ne réaffiche ni terme, ni document, ni extrait. Pour un consommateur
qui détient **séparément** les empreintes exactes du sujet et de cette sortie,
`matches_absence(proof, expected_proof_sha256=..., expected_subject_sha256=...)`
compare la forme et les pins. Cela n’établit pas l’origine du reçu, ne remplace
pas un contrôle frais d’instance/STOP et ne qualifie ni Qwen ni l’exécution.
Un raccord futur à la voie M03 native devra réutiliser ses propres contrôles
d’admission et transposer explicitement son manifeste au contrat ici testé.

~~~sh
python3 -B -S -m unittest -v tests.test_m06_literal_absence
~~~

Recette exécutée : **5 tests synthétiques passés**, dont Unicode/CRLF,
correspondance traversant un bord de page déplacé pour respecter UTF-8,
pages manquantes/répétées/réordonnées, sujet périmé, non-recherche et
distinction document vide vérifié vs document manquant.
