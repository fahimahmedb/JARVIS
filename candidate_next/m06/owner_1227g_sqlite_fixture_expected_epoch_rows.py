#!/usr/bin/env python3
"""Oracle de cohérence des lignes attendues par epoch — fixture SQLite fictive.

Réutilise la fonction versionnée ``expected_rows`` (et la constante ``DBS``)
de ``tools/m06_f24_sqlite_dev.py`` : le fichier source est analysé par AST et
seules ces définitions sont exécutées dans un environnement vierge, exactement
comme le fait le ``select()`` de la source versionnée. Aucune copie de la
logique métier, aucune exécution du module complet.

Schéma fixture reproduit depuis ``seed()`` de la source versionnée :
``epoch(generation INTEGER NOT NULL)``, ``item(project TEXT PRIMARY KEY,
task TEXT, proof TEXT)``, ``PRAGMA user_version=1``.

Toutes les fixtures sont construites en mémoire (``sqlite3.connect(":memory:")``)
sur des objets entièrement fictifs : aucune écriture de base réelle, aucun
fichier créé, aucun réseau, aucun effet hors processus.

Rapport d'écarts par identifiant (colonne ``project``) :
- STALE_ROW             : ligne d'un autre epoch (ancienne) pour un identifiant
                           attendu de l'epoch cible ;
- MISSING_ROW           : identifiant attendu absent ;
- EXTRA_ROW             : identifiant supplémentaire ;
- DUPLICATE_IDENTIFIER  : identifiant présent plusieurs fois ;
- EPOCH_TABLE_EMPTY / GENERATION_MISMATCH : marqueur d'epoch absent ou ancien ;
- SCHEMA_VERSION        : ``user_version`` différent du schéma fixture ;
- DATABASE_ABSENT / UNKNOWN_DATABASE : objet du groupe manquant ou hors contrat.

Une ligne ancienne, absente ou supplémentaire rend ``valid=False`` pour
l'epoch cible et apparaît nominativement dans le rapport.
"""

from __future__ import annotations

import argparse
import ast
import sqlite3
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = REPO_ROOT / "tools" / "m06_f24_sqlite_dev.py"
SCHEMA_VERSION = 1  # PRAGMA user_version=1 posé par seed() dans la source versionnée

Row = Tuple[str, str, str]
Finding = Dict[str, object]


class ContractError(RuntimeError):
    """La source versionnée n'expose pas l'interface attendue."""


class _Contract:
    def __init__(self, source: Path, expected_rows, dbs: Sequence[str]):
        self.source = source
        self.expected_rows = expected_rows
        self.dbs = tuple(dbs)


_CONTRACT: Optional[_Contract] = None


def _parse_contract(path: Path) -> _Contract:
    """Charge expected_rows + DBS depuis la source versionnée, par AST."""
    if not path.is_file():
        raise ContractError(f"source versionnée introuvable: {path}")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    env: dict = {}
    found = set()
    for node in tree.body:
        keep = False
        if isinstance(node, ast.FunctionDef) and node.name == "expected_rows":
            keep = True
        elif isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "DBS"
            for target in node.targets
        ):
            keep = True
        if keep:
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), env)
            found.add(
                node.name
                if isinstance(node, ast.FunctionDef)
                else "DBS"
            )
    missing = {"expected_rows", "DBS"} - found
    if missing:
        raise ContractError(f"interface absente de {path.name}: {sorted(missing)}")
    dbs = tuple(env["DBS"])
    if len(dbs) < 2:
        raise ContractError(f"DBS incomplet dans {path.name}: {dbs!r}")
    return _Contract(path, env["expected_rows"], dbs)


def load_versioned_contract(source: Optional[Path] = None) -> _Contract:
    """Retourne (et met en cache) le contrat versionné chargé par AST."""
    global _CONTRACT
    path = Path(source) if source is not None else DEFAULT_SOURCE
    if _CONTRACT is not None and _CONTRACT.source == path:
        return _CONTRACT
    contract = _parse_contract(path)
    _CONTRACT = contract
    return contract


def expected_rows(rel: str, epoch: int):
    """Rappel direct de la fonction versionnée (réutilisation, pas de copie)."""
    return load_versioned_contract().expected_rows(rel, epoch)


def fixture_dbs() -> Tuple[str, ...]:
    """Les objets fictifs du contrat versionné (DBS)."""
    return load_versioned_contract().dbs


# ---------------------------------------------------------------------------
# Fixtures SQLite entièrement fictives (jamais de fichier, toujours mémoire)
# ---------------------------------------------------------------------------

def fixture_connection(rel: str, epoch: int, conn=None) -> sqlite3.Connection:
    """Base fixture en mémoire reproduisant seed() pour un objet et un epoch."""
    contract = load_versioned_contract()
    if rel not in contract.dbs:
        raise ContractError(f"objet fixture hors contrat versionné: {rel}")
    if conn is None:
        conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE epoch (generation INTEGER NOT NULL)")
    conn.execute("CREATE TABLE item (project TEXT PRIMARY KEY, task TEXT, proof TEXT)")
    conn.execute(f"PRAGMA user_version={int(SCHEMA_VERSION)}")
    conn.execute("INSERT INTO epoch VALUES (?)", (int(epoch),))
    conn.executemany(
        "INSERT INTO item VALUES (?, ?, ?)",
        contract.expected_rows(rel, int(epoch)),
    )
    conn.commit()
    return conn


def fixture_group(epoch: int) -> Dict[str, sqlite3.Connection]:
    """Un groupe de fixtures en mémoire, une base par objet du contrat."""
    contract = load_versioned_contract()
    return {rel: fixture_connection(rel, epoch) for rel in contract.dbs}


def close_group(group: Mapping[str, object]) -> None:
    for conn in group.values():
        if conn is not None and hasattr(conn, "close"):
            conn.close()


def write_row(conn: sqlite3.Connection, identifier: str, task: str, proof: str) -> None:
    """Écriture fixture (mutation de test uniquement, base en mémoire)."""
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO item VALUES (?, ?, ?)",
            (identifier, task, proof),
        )


def delete_row(conn: sqlite3.Connection, identifier: str) -> None:
    with conn:
        conn.execute("DELETE FROM item WHERE project = ?", (identifier,))


def write_generation(conn: sqlite3.Connection, epoch: int) -> None:
    with conn:
        conn.execute("DELETE FROM epoch")
        conn.execute("INSERT INTO epoch VALUES (?)", (int(epoch),))


# ---------------------------------------------------------------------------
# Lecture d'état et oracle d'écarts
# ---------------------------------------------------------------------------

def read_epoch_state(conn) -> Optional[dict]:
    """État lecture seule d'une fixture : user_version, générations, lignes.

    Retourne None si la base du groupe est absente (aucune connexion).
    """
    if conn is None:
        return None
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    generations = [int(row[0]) for row in conn.execute("SELECT generation FROM epoch")]
    raw = conn.execute("SELECT project, task, proof FROM item ORDER BY project").fetchall()
    rows: Dict[str, Row] = {}
    duplicates: List[str] = []
    for identifier, task, proof in raw:
        if identifier in rows:
            duplicates.append(identifier)
        rows[identifier] = (task, proof)
    return {
        "user_version": int(version),
        "generations": generations,
        "rows": rows,
        "duplicates": sorted(set(duplicates)),
        "raw_count": len(raw),
    }


def _as_state(value) -> Optional[dict]:
    if value is None:
        return None
    if isinstance(value, dict) and "rows" in value:
        return value
    if hasattr(value, "execute"):
        return read_epoch_state(value)
    raise TypeError(f"état de fixture non lisible: {value!r}")


def diff_epoch_state(state, rel: str, epoch: int, expected_rows_fn=None) -> List[Finding]:
    """Rapport d'écarts par identifiant pour une base du groupe, epoch cible."""
    contract = load_versioned_contract()
    if state is None:
        return [{"identifier": None, "kind": "DATABASE_ABSENT",
                 "expected": rel, "observed": None}]
    if rel not in contract.dbs:
        return [{"identifier": None, "kind": "UNKNOWN_DATABASE",
                 "expected": list(contract.dbs), "observed": rel}]
    oracle = expected_rows_fn or contract.expected_rows
    expected = {row[0]: (row[1], row[2]) for row in oracle(rel, int(epoch))}
    findings: List[Finding] = []

    if state["user_version"] != SCHEMA_VERSION:
        findings.append({"identifier": None, "kind": "SCHEMA_VERSION",
                         "expected": SCHEMA_VERSION,
                         "observed": state["user_version"]})

    generations = list(state["generations"])
    if generations != [int(epoch)]:
        kind = "EPOCH_TABLE_EMPTY" if not generations else "GENERATION_MISMATCH"
        findings.append({"identifier": None, "kind": kind,
                         "expected": [int(epoch)], "observed": generations})

    observed: Dict[str, Row] = state["rows"]
    for identifier in state.get("duplicates", []):
        findings.append({"identifier": identifier,
                          "kind": "DUPLICATE_IDENTIFIER",
                          "expected": expected.get(identifier),
                          "observed": observed.get(identifier)})

    for identifier in sorted(expected):
        if identifier not in observed:
            findings.append({"identifier": identifier, "kind": "MISSING_ROW",
                             "expected": expected[identifier],
                             "observed": None})
        elif observed[identifier] != expected[identifier]:
            findings.append({"identifier": identifier, "kind": "STALE_ROW",
                             "expected": expected[identifier],
                             "observed": observed[identifier]})

    for identifier in sorted(set(observed) - set(expected)):
        findings.append({"identifier": identifier, "kind": "EXTRA_ROW",
                         "expected": None, "observed": observed[identifier]})

    return findings


def report_epoch_group(states: Mapping[str, object], epoch: int,
                       expected_rows_fn=None) -> dict:
    """Rapport complet du groupe : chaque objet du contrat doit être présent.

    ``states`` : mapping rel -> connexion fixture ou état déjà lu (dict).
    Les écarts sont regroupés par identifiant dans ``by_identifier``.
    """
    contract = load_versioned_contract()
    rels = list(dict.fromkeys([*contract.dbs, *states.keys()]))
    databases: Dict[str, dict] = {}
    for rel in rels:
        value = states.get(rel)
        state = None if value is None else _as_state(value)
        findings = diff_epoch_state(state, rel, epoch, expected_rows_fn)
        by_identifier: Dict[object, List[str]] = {}
        for finding in findings:
            by_identifier.setdefault(finding["identifier"], []).append(
                str(finding["kind"]))
        databases[rel] = {
            "ok": not findings,
            "findings": findings,
            "by_identifier": by_identifier,
        }
    valid = bool(databases) and all(entry["ok"] for entry in databases.values())
    return {"epoch": int(epoch), "valid": valid, "databases": databases}


def validate_epoch_group(states: Mapping[str, object], epoch: int,
                         expected_rows_fn=None) -> bool:
    """L'epoch cible n'est validé que si aucun écart, sur tous les objets."""
    return bool(report_epoch_group(states, epoch, expected_rows_fn)["valid"])


def format_report(report: Mapping[str, object]) -> str:
    """Rapport humain écarts-par-identifiant, ligne par écart."""
    lines = [f"epoch={report['epoch']} valid={report['valid']}"]
    for rel, entry in report["databases"].items():  # type: ignore[union-attr]
        lines.append(f"{rel}: {'OK' if entry['ok'] else 'ECART'}")
        for finding in entry["findings"]:
            identifier = finding["identifier"]
            label = identifier if identifier is not None else "<base>"
            lines.append(
                f"  [{label}] {finding['kind']}: "
                f"attendu={finding['expected']!r} observe={finding['observed']!r}"
            )
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Démo exécutable : positif multi-epoch, puis contre-exemples attendus."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epoch", type=int, default=3,
                        help="epoch cible supplémentaire de la démonstration")
    args = parser.parse_args(argv)
    contract = load_versioned_contract()
    projects = contract.dbs[0]

    for epoch in dict.fromkeys((1, 2, args.epoch)):
        group = fixture_group(epoch)
        try:
            report = report_epoch_group(group, epoch)
            print(format_report(report))
            assert report["valid"], report

            write_row(group[projects], "A",
                      f"task-A-{epoch - 1}", f"proof-A-{epoch - 1}")
            stale = report_epoch_group(group, epoch)
            print(format_report(stale))
            assert not stale["valid"]
            kinds = stale["databases"][projects]["by_identifier"]
            assert kinds.get("A") == ["STALE_ROW"], kinds
        finally:
            close_group(group)

        group = fixture_group(epoch)
        try:
            delete_row(group[projects], "B")
            missing = report_epoch_group(group, epoch)
            print(format_report(missing))
            assert not missing["valid"]
            assert missing["databases"][projects]["by_identifier"].get("B") == ["MISSING_ROW"]
        finally:
            close_group(group)

        group = fixture_group(epoch)
        try:
            write_row(group[projects], "Z", f"task-Z-{epoch}", f"proof-Z-{epoch}")
            extra = report_epoch_group(group, epoch)
            assert not extra["valid"]
            assert extra["databases"][projects]["by_identifier"].get("Z") == ["EXTRA_ROW"]
            print(format_report(extra))
        finally:
            close_group(group)

    print("PASS_ORACLE_EXPECTED_EPOCH_ROWS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
