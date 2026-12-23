"""Owner-taught arithmetic programs. Source is interpreted, never imported or eval'd."""

import ast
from fractions import Fraction
import hashlib
import json
import operator
import re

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
