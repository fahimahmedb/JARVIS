"""Read the same bounded documentary dossier with meaningful terms per piece.

Manual and offline only. A plan records choices and a separate digest pins
them; it neither grants rights nor turns an unsearched file into a negative
result. No task, model, live reader, lease or native receipt is created here.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
import sys

from .core import Refusal, canonical, digest
from .m04_comparison import check_pair, compare_fr
from .m04_findings import owner_brief
from .m04_plan import MAX_BYTES, MODES, _Parser, _read_plan
from .memory import (DocumentGrant, GitMemory, HEX64, document_matches,
                     document_page, valid_document_query, verify_document_pages)
from .model import strict_json
from .owner_document import REPOSITORY, capture_reader

SCHEMA = "JARVIS-M04-DOSSIER/1"
RECEIPT = "JARVIS-M04-DOSSIER-RECEIPT/1"
MAX_SOURCES = 8
MAX_TOTAL_BYTES = 4 * 1024 * 1024
MAX_PER_SOURCE = 4
LINES_PER_TERM = 3  # same coordinates retained by the profiled M04 producer
KEYS = {"schema", "repository", "mode", "commit", "objective",
        "sources", "primary_queries", "minimum_contents"}


def _need(ok, code="M04_DOSSIER_FORMAT"):
    if not ok:
        raise Refusal(code)


def _terms(terms, lower, upper):
    return (type(terms) is list and lower <= len(terms) <= upper
            and all(type(q) is str and valid_document_query(q) and q.strip() for q in terms)
            and len(terms) == len(set(terms)))


@dataclass(frozen=True)
class Piece:
    path: str
    blob_oid: str
    sha256: str
    queries: tuple[str, ...]


@dataclass(frozen=True)
class Dossier:
    grant: DocumentGrant
    mode: str
    objective: str
    pieces: tuple[Piece, ...]
    primary_queries: tuple[str, ...]
    minimum_contents: int
    sha256: str


def parse_dossier(raw, *, expected_plan_sha256):
    """Check the operator's pin before interpreting the finite selection."""
    _need(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES
          and type(expected_plan_sha256) is str and HEX64.fullmatch(expected_plan_sha256)
          and digest(raw) == expected_plan_sha256, "M04_DOSSIER_PIN")
    body = strict_json(raw.decode("utf-8"))
    _need(type(body) is dict and body.keys() == KEYS
          and body["schema"] == SCHEMA and body["repository"] == REPOSITORY
          and type(body["mode"]) is str and body["mode"] in MODES
          and type(body["objective"]) is str and 0 < len(body["objective"]) <= 512
          and body["objective"].isprintable() and body["objective"].strip()
          and type(body["sources"]) is list and 1 <= len(body["sources"]) <= MAX_SOURCES
          and _terms(body["primary_queries"], 2, MAX_PER_SOURCE)
          and type(body["minimum_contents"]) is int
          and 1 <= body["minimum_contents"] <= len(body["sources"]))
    check_pair(body["primary_queries"])
    pieces = []
    for row in body["sources"]:
        _need(type(row) is dict and row.keys() == {"path", "blob_oid", "sha256", "queries"}
              and type(row["path"]) is type(row["blob_oid"]) is type(row["sha256"]) is str
              and HEX64.fullmatch(row["sha256"]) and _terms(row["queries"], 0, MAX_PER_SOURCE))
        pieces.append(Piece(row["path"], row["blob_oid"], row["sha256"], tuple(row["queries"])))
    _need(set(body["primary_queries"]) <= {q for row in pieces for q in row.queries},
          "M04_DOSSIER_PRIMARY_NOT_REQUESTED")
    grant = DocumentGrant("JARVIS", body["commit"], tuple((r.path, r.blob_oid) for r in pieces))
    by_blob, by_hash = {}, {}
    for row in pieces:
        _need(by_blob.setdefault(row.blob_oid, row.sha256) == row.sha256
              and by_hash.setdefault(row.sha256, row.blob_oid) == row.blob_oid,
              "M04_DOSSIER_CONFLICTING_PINS")
    return Dossier(grant, body["mode"], body["objective"], tuple(pieces),
                   tuple(body["primary_queries"]), body["minimum_contents"], expected_plan_sha256)


def _read(plan, root):
    if plan.mode == "HISTORICAL_CAPTURE_ONLY":
        return capture_reader(root, plan.grant)
    directory = Path(root)
    _need(directory.is_dir() and not directory.is_symlink(), "M04_DOSSIER_LOCAL_ROOT")
    directory = directory.resolve()
    return GitMemory(directory.parent, directory.name, plan.grant.project)


def _inspect(reader, plan):
    grant = plan.grant
    _need(reader.head() == grant.commit, "CANONICAL_HEAD_DRIFT")
    checked, total = [], 0
    for piece in plan.pieces:
        doc = reader.read_document(grant, piece.path)
        pages = [document_page(doc, i) for i in range(max(1, len(doc.segments)))]
        verified = verify_document_pages(grant, piece.path, pages)
        _need(verified.blob == piece.blob_oid and verified.sha256 == piece.sha256,
              "M04_DOSSIER_SOURCE_PIN")
        total += verified.size
        _need(total <= MAX_TOTAL_BYTES, "M04_DOSSIER_SIZE")
        checked.append(dict(path=piece.path, blob=verified.blob, sha256=verified.sha256,
                            bytes=verified.size, segments=len(pages), coverage="COMPLETE_VERIFIED",
                            search=[document_matches(verified, q, LINES_PER_TERM) for q in piece.queries]))
    _need(reader.head() == grant.commit, "CANONICAL_HEAD_DRIFT")
    return dict(status="OWNER_DOCUMENT_INSPECTION_ONLY", mode=plan.mode,
                project=grant.project, commit=grant.commit, total_bytes=total, sources=checked,
                remote_freshness="NOT_ESTABLISHED_BY_THIS_COMMAND", mission_qualified=False,
                model_used=False, search_semantics="CASE_SENSITIVE_LITERAL_WITHIN_LINE")


def _screen(inspected):
    """Check necessary shape only, never decide if a quote is valid for M06."""
    checks = []
    for row in inspected["sources"]:
        searches = row["search"]
        status = ("NOT_REQUESTED" if not searches else
                  "HAS_LITERAL_MATCH" if any(item["matching_lines"] for item in searches) else
                  "NO_LITERAL_MATCH")
        checks.append(dict(path=row["path"], pages=row["segments"],
                           grouped_searches=int(bool(searches)), status=status))
    n = sum(row["pages"] + row["grouped_searches"] for row in checks)
    reasons = ["SOURCE_WITHOUT_LITERAL_MATCH" for row in checks if row["status"] != "HAS_LITERAL_MATCH"]
    if len(checks) > 7:
        reasons.append("MORE_THAN_SEVEN_SOURCES")
    if n > 128:
        reasons.append("OBSERVATION_LIMIT_EXCEEDED")
    return dict(status="NOT_READY_FOR_PROFILED_DEV" if reasons else "M06_REVIEW_STILL_REQUIRED",
                reasons=sorted(set(reasons)), paths=checks,
                logical_observations=n, limit=128, native_receipt="NOT_CREATED",
                permission_granted=False)


def _brief_text(brief, primary, screen):
    per_query = {item["query"]: item for item in brief["findings"]}
    text = compare_fr(dict(brief, findings=[per_query[q] for q in primary]))
    n = screen["logical_observations"]
    text += f"\nRaccord DEV : {n} observations logiques estimées, plafond {screen['limit']}."
    if screen["status"] == "M06_REVIEW_STILL_REQUIRED":
        text += "\nAu moins une correspondance littérale par pièce ; chaque citation reste à vérifier par M06."
    else:
        text += "\nLe passage DEV strict n’est pas prêt : " + ", ".join(screen["reasons"]) + "."
        for row in screen["paths"]:
            if row["status"] in {"NOT_REQUESTED", "NO_LITERAL_MATCH"}:
                why = ("non interrogé" if row["status"] == "NOT_REQUESTED"
                       else "aucune correspondance aux libellés demandés")
                text += f"\n   {row['path']} : {why}."
    if len(per_query) > len(primary):
        text += "\nAutres libellés et références : dans le reçu JSON."
    return text


def inspect_dossier(raw, *, expected_plan_sha256, root, mode):
    plan = parse_dossier(raw, expected_plan_sha256=expected_plan_sha256)
    _need(mode == plan.mode, "M04_DOSSIER_MODE")
    result = _inspect(_read(plan, root), plan)
    summary = owner_brief(result, minimum_contents=plan.minimum_contents)
    screen = _screen(result)
    rows = [dict(path=p.path, blob_oid=p.blob_oid, sha256=p.sha256, queries=list(p.queries))
            for p in plan.pieces]
    keys = ("path", "blob", "sha256", "bytes", "segments", "coverage")
    receipt = dict(schema=RECEIPT, status="MANUAL_OFFLINE_DOSSIER_ONLY",
                   repository=REPOSITORY, project=plan.grant.project, commit=plan.grant.commit,
                   mode=plan.mode, plan_sha256=plan.sha256, total_bytes=result["total_bytes"],
                   retained_sources=[{k: row[k] for k in keys} for row in result["sources"]],
                   primary_queries=list(plan.primary_queries), question_candidate=dict(
                       schema="D04-CANDIDATE-NOT-AUTHORIZED/1", task="D04-v1",
                       objective=plan.objective, manifest=rows, execution="NOT_STARTED"),
                   comparison=summary, profile_screen=screen,
                   summary_fr=_brief_text(summary, plan.primary_queries, screen),
                   remote_freshness=result["remote_freshness"], authority_granted=False,
                   mission_qualified=False, task_finish="NOT_EXECUTED", model_used=False)
    return dict(receipt, result_sha256=digest(canonical(receipt).encode("utf-8")))


def main(argv=None):
    parser = _Parser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--repo-root", help="explicit trusted local JARVIS copy")
    source.add_argument("--capture", help="explicit trusted historical capture")
    parser.add_argument("--dossier", required=True, help="frozen JSON selection")
    parser.add_argument("--expected-plan-sha256", required=True, help="independently held SHA-256")
    parser.add_argument("--texte", action="store_true", help="summary without raw source excerpts")
    args = parser.parse_args(argv)
    try:
        archived = args.capture is not None
        result = inspect_dossier(
            _read_plan(args.dossier), expected_plan_sha256=args.expected_plan_sha256,
            mode="HISTORICAL_CAPTURE_ONLY" if archived else "LOCAL_MAIN_ONLY",
            root=args.capture if archived else args.repo_root)
        if args.texte:
            print(result["summary_fr"])
            print("Demande :", result["plan_sha256"])
            print("Résultat :", result["result_sha256"])
        else:
            print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (Refusal, ValueError, TypeError, OSError, RecursionError, EOFError, KeyboardInterrupt):
        print('{"status":"BLOCK","reason":"M04_DOSSIER_OFFLINE_INSPECTION_REFUSED"}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
