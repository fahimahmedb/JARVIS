"""Owner-taught arithmetic programs. Source is interpreted, never imported or eval'd."""

import ast
from fractions import Fraction
import hashlib
import json
import operator
from pathlib import Path
import re

import p0_missions
from p0_core import canonical, digest as sha256

SCHEMA = """CREATE TABLE IF NOT EXISTS lessons(
 epoch INTEGER, name TEXT, tid TEXT UNIQUE, source TEXT, examples TEXT, digest TEXT,
 active INTEGER, PRIMARY KEY(epoch,name,tid));
 CREATE UNIQUE INDEX IF NOT EXISTS current_formula ON lessons(epoch,name) WHERE active=1;"""
HELP = """Exemple avec quatre lignes d’apprentissage puis deux de contrôle, chaque ligne donne x,y,résultat.
/apprendre cout 0,0,5 1,0,7 0,1,8 1,1,10 | 3,2,17 4,1,16
/calcul cout 6 2
/formules
/retirer cout
Les coefficients sont entiers. Vérifie la formule proposée avant toute décision."""
OPS = {ast.Add: operator.add, ast.Mult: operator.mul}


def run(source, x, y):
    def visit(node):
        if (
            isinstance(node, ast.Constant)
            and type(node.value) == int
            and abs(node.value) <= 1000000
        ):
            return node.value
        if isinstance(node, ast.Name) and node.id in ("x", "y"):
            return x if node.id == "x" else y
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -visit(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](visit(node.left), visit(node.right))
        raise ValueError

    if len(source) > 100:
        raise ValueError
    return visit(ast.parse(source, mode="eval").body)


def fit(rows):
    # Solve f(x,y) = a + b*x + c*y + d*x*y on training examples only.
    matrix = [[Fraction(n) for n in (1, x, y, x * y, z)] for x, y, z in rows]
    for i in range(4):
        k = next((k for k in range(i, len(rows)) if matrix[k][i]), None)
        if k is None:
            raise ValueError
        matrix[k], matrix[i] = matrix[i], matrix[k]
        basis = matrix[i] = [n / matrix[i][i] for n in matrix[i]]
        for k, r in enumerate(matrix):
            if k != i:
                matrix[k] = [n - r[i] * m for n, m in zip(r, basis)]
    terms = []
    for r, suffix in zip(matrix, ("", " * x", " * y", " * x * y")):
        value = r[-1]
        if value.denominator != 1 or abs(value) > 1000000:
            raise ValueError
        if value:
            terms.append(str(value) + suffix)
    return " + ".join(terms) or "0"


def number(token):
    if not re.fullmatch(r"-?[0-9]{1,7}", token) or abs(int(token)) > 1000000:
        raise ValueError
    return int(token)


def parse(tokens):
    rows = [tuple(map(number, t.split(","))) for t in tokens]
    if any(len(r) != 3 for r in rows):
        raise ValueError
    return rows


def digest(source, examples):
    return hashlib.sha256((source + "\n" + examples).encode()).hexdigest()


class Unknown(ValueError):
    """A mission result cannot be promoted as learned, sourced text."""


def _plain(text):
    # Match the renderer: brackets quoted from a document are data, not citations.
    return p0_missions.CITE_RE.sub(lambda m: "〔" + m.group(1) + "〕", text)


def _database_home(db):
    rows = db.execute("PRAGMA database_list").fetchall()
    main = [r for r in rows if r[1] == "main"]
    if len(main) != 1 or not main[0][2]:
        raise Unknown("UNKNOWN_CONVERSATION_HOME")
    return Path(main[0][2]).resolve(strict=True).parent


def _archived_claims(evidence):
    if (
        type(evidence) is not dict
        or evidence.get("version") != 1
        or evidence.get("scope") != p0_missions.EVIDENCE_SCOPE
        or type(evidence.get("claims")) is not list
        or not evidence["claims"]
    ):
        raise Unknown("UNKNOWN_MISSING_VERIFIED_FACTS")
    if len(evidence["claims"]) != 1:
        # Do not silently reconcile competing claims into a promoted lesson.
        # Further facts can be learned separately after their own verification.
        raise Unknown("UNKNOWN_COMPOSITE_OR_CONTRADICTORY_RESULT")
    archived = []
    observed = []
    for claim in evidence["claims"]:
        if (
            type(claim) is not dict
            or set(claim) != {"text", "witnesses"}
            or type(claim["text"]) is not str
            or type(claim["witnesses"]) is not list
            or not claim["witnesses"]
        ):
            raise Unknown("UNKNOWN_MALFORMED_VERIFIED_FACT")
        citations = []
        for witness in claim["witnesses"]:
            if (
                type(witness) is not dict
                or set(witness) != {"source_number", "line", "start_byte", "end_byte"}
                or type(witness["source_number"]) is not int
            ):
                raise Unknown("UNKNOWN_MALFORMED_CITATION")
            citations.append(witness["source_number"])
        if citations != sorted(set(citations)):
            raise Unknown("UNKNOWN_AMBIGUOUS_CITATION")
        observed.append({"claim": claim["text"], "citations": citations})
        archived.append(claim)
    return archived, observed


def verified_packet(db, epoch, source_tid):
    """Recompute the learnable part of one archived P0 result, never its advice.

    The native answer, its citations and the P0 receipt are checked before the
    independent verifier sees the exact claims. Only quoted source lines and
    their coordinates cross the corpus boundary; model reasoning does not.
    """
    try:
        if type(epoch) is not int or not re.fullmatch(r"[a-f0-9]{32}", source_tid or ""):
            raise Unknown("UNKNOWN_LEARNING_REQUEST")
        row = db.execute(
            "SELECT * FROM turns WHERE tid=? AND epoch=? AND status='done'",
            (source_tid, epoch),
        ).fetchone()
        if row is None or not p0_missions.is_mission(row["question"]):
            raise Unknown("UNKNOWN_VERIFIED_RESULT")
        receipt = json.loads(row["receipt"])
        docs = json.loads(row["docs"])
        # Native chat writes canonical JSON. Refuse ambiguous duplicate-key or
        # reformatted records instead of silently normalising a restored row.
        if canonical(receipt) != row["receipt"] or canonical(docs) != row["docs"]:
            raise Unknown("UNKNOWN_NONCANONICAL_ARCHIVE")

        # Import lazily: chat imports this module for arithmetic learning.
        import chat

        if Path(chat.HOME).resolve(strict=True) != _database_home(db):
            raise Unknown("UNKNOWN_RESTORED_IDENTITY")
        selected_messages = [
            m
            for m in chat.history(row["cid"])
            if m.get("message_uid") in {"u" + row["tid"], "a" + row["tid"]}
        ]
        messages = {m.get("message_uid"): m for m in selected_messages}
        if len(selected_messages) != 2 or set(messages) != {
            "u" + row["tid"],
            "a" + row["tid"],
        }:
            raise Unknown("UNKNOWN_NATIVE_MESSAGES")
        answer = messages["a" + row["tid"]]
        chat.verify_turn_continuity(
            row, receipt, messages["u" + row["tid"]], answer
        )

        parsed = p0_missions.parse_mission(row["question"])
        if (
            receipt.get("verifier_verdict") != p0_missions.MATCHED
            or receipt.get("verifier_issues") != []
            or receipt.get("p0_status") != "DONE_VERIFIED"
            or not re.fullmatch(r"[a-f0-9]{64}", receipt.get("p0_receipt_sha256") or "")
            or receipt.get("mission_project") != parsed["project"]
            or receipt.get("mission_commit") != row["mission_commit"]
            or parsed["commit_ref"] not in (None, row["mission_commit"])
            or receipt.get("model") != chat.MODEL
            or receipt.get("model_evidence") != "local_peer_and_mapped_file"
            or receipt.get("expected_model_sha256") != chat.MODEL_SHA
            or type(receipt.get("model_calls")) is not int
            or receipt["model_calls"] < 1
        ):
            raise Unknown("UNKNOWN_UNVERIFIED_MISSION_RESULT")
        if (
            type(docs) is not list
            or type(receipt.get("verified_sources")) is not list
            or len(docs) != len(receipt["verified_sources"])
            or type(receipt.get("citations")) is not list
        ):
            raise Unknown("UNKNOWN_SOURCE_LEDGER")

        sources = []
        citations = {}
        for number, (doc, source) in enumerate(
            zip(docs, receipt["verified_sources"]), 1
        ):
            if (
                type(doc) is not dict
                or set(doc) != {"name", "text", "sha256"}
                or type(source) is not dict
                or source.get("number") != number
                or source.get("commit") != row["mission_commit"]
                or source.get("slice_sha256") != doc["sha256"]
                or sha256(doc["text"].encode()) != doc["sha256"]
                or source.get("end_byte") - source.get("start_byte")
                != len(doc["text"].encode())
            ):
                raise Unknown("UNKNOWN_ALTERED_SOURCE")
            sources.append({**source, "text": doc["text"]})
            citations[number] = {"number": number, "name": doc["name"], "sha256": doc["sha256"]}
        if any(
            type(c) is not dict or c.get("number") not in citations or c != citations[c.get("number")]
            for c in receipt["citations"]
        ):
            raise Unknown("UNKNOWN_ALTERED_CITATION")

        archived, observed = _archived_claims(receipt.get("decision_evidence"))
        synthesis = {
            "observed_facts": observed,
            "unknowns": [],
            "risks": [],
            "recommendation": "",
        }
        verification = p0_missions.verify_synthesis(
            synthesis, sources, parsed["question"]
        )
        if (
            verification.get("verdict") != p0_missions.MATCHED
            or verification.get("issues") != []
            or canonical(verification.get("claims")) != canonical(archived)
        ):
            raise Unknown("UNKNOWN_FACT_OR_CITATION_MISMATCH")

        used = set()
        rendered = set(answer["content"].splitlines())
        learned = []
        for claim in archived:
            refs = " ".join(
                f"[{w['source_number']}] L{w['line']}" for w in claim["witnesses"]
            )
            if f"- « {_plain(claim['text'])} » {refs}" not in rendered:
                raise Unknown("UNKNOWN_FACT_NOT_IN_NATIVE_ANSWER")
            witnesses = []
            for witness in claim["witnesses"]:
                number = witness["source_number"]
                source = sources[number - 1]
                if number not in citations:
                    raise Unknown("UNKNOWN_CITATION_OUT_OF_BOUNDS")
                used.add(number)
                witnesses.append(
                    {
                        **witness,
                        "path": source["path"],
                        "commit": source["commit"],
                        "blob_oid": source["blob_oid"],
                        "blob_sha256": source["blob_sha256"],
                        "slice_sha256": source["slice_sha256"],
                        "source_start_line": source["start_line"],
                        "source_end_line": source["end_line"],
                        "source_start_byte": source["start_byte"],
                        "source_end_byte": source["end_byte"],
                    }
                )
            learned.append({"text": claim["text"], "witnesses": witnesses})
        return {
            "source_turn": row["tid"],
            "source_receipt_sha256": sha256(row["receipt"].encode()),
            "answer_sha256": receipt["answer_sha256"],
            "mission_project": receipt["mission_project"],
            "mission_commit": receipt["mission_commit"],
            "p0_receipt_sha256": receipt["p0_receipt_sha256"],
            "verdict": p0_missions.MATCHED,
            "scope": p0_missions.EVIDENCE_SCOPE,
            "project_truth": "UNKNOWN",
            "claims": learned,
            "citations": [citations[n] for n in sorted(used)],
        }
    except Unknown:
        raise
    except Exception as exc:
        # Native continuity and P0 use distinct exception types. This public
        # boundary deliberately converts every ordinary validation failure to
        # UNKNOWN; interrupts and other BaseExceptions still propagate.
        raise Unknown("UNKNOWN_ALTERED_OR_INCOMPLETE_RESULT") from exc


def handles(q):
    return q.split(maxsplit=1)[0] in ("/apprendre", "/calcul", "/formules", "/retirer")


def apply(db, row):
    q = row["question"]
    cmd, *args = q.split()
    epoch = row["epoch"]
    info = dict(
        model=None, model_calls=0, model_evidence="local_arithmetic", operation=cmd
    )

    def response(text, **data):
        return text, {**info, **data}

    if json.loads(row["docs"]):
        return response("Pièces non admises pour ce calcul.")
    if cmd == "/formules":
        items = db.execute(
            "SELECT name,source,examples,digest FROM lessons WHERE epoch=? AND active=1 ORDER BY name",
            (epoch,),
        ).fetchall()
        return response(
            "\n".join(
                f"{n} → {s}" if digest(s, e) == d else f"{n} indisponible"
                for n, s, e, d in items
            )
            or HELP
        )
    if not args or not re.fullmatch("[a-z][a-z0-9_]{0,23}", args[0]):
        return response(HELP)
    name = args.pop(0)
    old = db.execute(
        "SELECT * FROM lessons WHERE epoch=? AND name=? AND active=1", (epoch, name)
    ).fetchone()
    if cmd == "/retirer" and not args and old:
        db.execute("UPDATE lessons SET active=0 WHERE tid=?", (old["tid"],))
        return response(
            "Fonction retirée. Les reçus sont conservés.", retired=old["tid"]
        )
    try:
        if old:
            s = old["source"]
            if digest(s, old["examples"]) != old["digest"]:
                raise ValueError
            if cmd == "/calcul":
                args = args if len(args) != 1 or cmd != '/calcul' else str(args[0]).split(',')
            if cmd == "/calcul" and len(args) == 2:
                x, y = map(number, args)
                return response(
                    f"{name}({x}, {y}) = {run(s,x,y)}\nFormule apprise — {s}",
                    lesson=old["tid"],
                    program=old["digest"],
                )
            if cmd == "/apprendre":
                return response(
                    "Nom déjà actif. Retire explicitement la version précédente pour la remplacer."
                )
        if cmd != "/apprendre":
            return response("Fonction absente ou demande invalide. Consulte /formules.")
        if len(args) > 25 or args.count("|") != 1:
            raise ValueError
        i = args.index("|")
        if i < 4 or len(args) - i - 1 < 2:
            raise ValueError
        train = parse(args[:i])
        s = fit(train)
        test = parse(args[i + 1 :])
        rows = train + test
        if len(set(r[:2] for r in rows)) != len(rows) or any(
            run(s, x, y) != z for x, y, z in rows
        ):
            raise ValueError
        if (
            db.execute(
                "SELECT count(*) FROM lessons WHERE epoch=? AND active=1", (epoch,)
            ).fetchone()[0]
            >= 24
        ):
            return response("Limite de 24 fonctions actives.")
        examples = json.dumps([train, test])
        d = digest(s, examples)
        db.execute(
            "INSERT INTO lessons VALUES(?,?,?,?,?,?,1)",
            (epoch, name, row["tid"], s, examples, d),
        )
        return response(
            f"Fonction activée — {name}(x, y) = {s}\n{len(train)} exemples et {len(test)} contrôles conformes. Vérifie les unités avant usage.",
            program=d,
            held_out=len(test),
        )
    except (ValueError, SyntaxError):
        return response(
            "Données ambiguës, hors limites ou contrôle en échec. Aucun changement.\n"
            + HELP
        )
