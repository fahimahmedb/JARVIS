"""M03 · OWNER-20261227-D — fenêtre de lecture du contrat ReadOnlyGitProject.read.

DEV_CANDIDATE_ONLY : lecture locale sur fixtures synthétiques, aucun réseau,
aucune production, aucune qualification produit, aucun effet partagé.

Ce module ne réimplémente pas la lecture Git : il REUTILISE le contrat versionné
``deploy/conversation/p0_missions.py`` (``ReadOnlyGitProject.read``) et ajoute la
couche demandée par la mission :

- projeter la fenêtre ``start_line`` / ``max_lines`` et les limites exactes de
  lignes (``end_line``, octets, texte, identité commit/chemin/blob) ;
- refuser avant tout accès les index zéro/négatifs ou hors type, les fenêtres
  au-delà de la borne du contrat, les chemins refusés par le contrat ;
- refuser une réponse dont les métadonnées se contredisent ou qui provient
  d'un autre chemin/commit/projet que celui demandé ;
- revérifier indépendamment le résultat contre les octets sources quand ils
  sont fournis (dérive de blob, total de lignes, plage d'octets).
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import sys

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def _find_contract_dir() -> Path:
    """Localiser deploy/conversation versionné (dépôt de travail, JARVIS_REPO,
    ou copie lecture seule ``*_JARVIS-recette_ro`` voisine du workspace)."""
    here = Path(__file__).resolve()
    candidates = []
    env_repo = os.environ.get("JARVIS_REPO")
    if env_repo:
        candidates.append(Path(env_repo) / "deploy" / "conversation")
    for parent in here.parents:
        candidates.append(parent / "deploy" / "conversation")
    if len(here.parents) >= 2:
        for sibling in sorted(here.parents[1].glob("*_JARVIS-recette_ro")):
            candidates.append(sibling / "deploy" / "conversation")
    for candidate in candidates:
        if (candidate / "p0_missions.py").is_file():
            return candidate
    raise RuntimeError(
        "CONTRACT_SOURCE_NOT_FOUND : deploy/conversation/p0_missions.py introuvable "
        "à partir de " + str(here)
    )


_CONTRACT_DIR = _find_contract_dir()
if str(_CONTRACT_DIR) not in sys.path:
    sys.path.insert(0, str(_CONTRACT_DIR))

# Contrats réels du source versionné — aucune API inventée.
import p0_missions  # noqa: E402
from p0_missions import (  # noqa: E402
    HEX40_RE,
    MAX_CONTEXT_BYTES,
    MAX_READ_LINES,
    MissionRefusal,
    ReadOnlyGitProject,
    STEP_SCHEMA,
    digest,
    is_safe_git_path,
)

# Bornes de fenêtre reprises du contrat versionné (STEP_schema + read()).
MAX_START_LINE = STEP_SCHEMA["properties"]["start_line"]["maximum"]
MIN_START_LINE = STEP_SCHEMA["properties"]["start_line"]["minimum"]
MIN_MAX_LINES = STEP_SCHEMA["properties"]["max_lines"]["minimum"]

WINDOW_CONTRACT = {
    "start_line": {"minimum": MIN_START_LINE, "maximum": MAX_START_LINE},
    "max_lines": {"minimum": MIN_MAX_LINES, "maximum": MAX_READ_LINES},
    "max_context_bytes": MAX_CONTEXT_BYTES,
    "line_split": "LF-only (U+000A), CR/U+2028/U+2029 préservés dans la ligne",
    "source": "deploy/conversation/p0_missions.py::ReadOnlyGitProject.read",
}

_READ_RESULT_KEYS = frozenset(
    {
        "tool",
        "project",
        "commit",
        "path",
        "blob_oid",
        "blob_sha256",
        "start_line",
        "end_line",
        "total_lines",
        "start_byte",
        "end_byte",
        "slice_sha256",
        "text",
    }
)


class WindowRefusal(ValueError):
    """Refus déterministe de fenêtre/métadonnée (échec fermé, sans effet)."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def check_window(start_line, max_lines) -> None:
    """Préflight des bornes exactes du contrat, avant toute ouverture Git.

    Miroir strict de la garde ``ReadOnlyGitProject.read`` (``type(x) is not int``
    rejette aussi bool), étendu au plafond ``start_line`` du schéma d'étape.
    """
    if (
        type(start_line) is not int
        or start_line < MIN_START_LINE
        or start_line > MAX_START_LINE
    ):
        raise WindowRefusal(
            "WINDOW_START_LINE_INVALID",
            f"start_line doit être un entier ∈ [{MIN_START_LINE}, {MAX_START_LINE}] "
            f"(reçu {start_line!r})",
        )
    if (
        type(max_lines) is not int
        or max_lines < MIN_MAX_LINES
        or max_lines > MAX_READ_LINES
    ):
        raise WindowRefusal(
            "WINDOW_MAX_LINES_INVALID",
            f"max_lines doit être un entier ∈ [{MIN_MAX_LINES}, {MAX_READ_LINES}] "
            f"(reçu {max_lines!r})",
        )


def _inconsistent(detail: str):
    return WindowRefusal("READ_RESULT_INCONSISTENT", detail)


def _structural_lines(result: dict) -> list[str]:
    """Schéma et auto-cohérence des limites de la réponse read()."""
    if type(result) is not dict or not _READ_RESULT_KEYS <= set(result):
        raise WindowRefusal(
            "READ_RESULT_SCHEMA_INVALID",
            "Réponse read() sans toutes les clés du contrat.",
        )
    if result["tool"] != "read":
        raise _inconsistent(f"tool attendu « read », reçu {result['tool']!r}.")
    for key in ("start_line", "end_line", "total_lines", "start_byte", "end_byte"):
        if type(result[key]) is not int:
            raise _inconsistent(f"{key} doit être un entier strict.")
    if type(result["commit"]) is not str or not HEX40_RE.fullmatch(result["commit"]):
        raise _inconsistent("commit doit être un SHA-1 hexadécimal complet (40).")
    for key in ("blob_sha256", "slice_sha256"):
        if type(result[key]) is not str or not HEX64_RE.fullmatch(result[key]):
            raise _inconsistent(f"{key} doit être un SHA-256 hexadécimal complet (64).")
    if type(result["blob_oid"]) is not str or not HEX40_RE.fullmatch(result["blob_oid"]):
        raise _inconsistent("blob_oid doit être un SHA-1 hexadécimal complet.")
    if type(result["path"]) is not str or not is_safe_git_path(result["path"]):
        raise _inconsistent("path absent ou refusé par le contrat de chemin.")
    if type(result["text"]) is not str:
        raise _inconsistent("text doit être une chaîne.")
    if result["total_lines"] < 1:
        raise _inconsistent("total_lines doit être ≥ 1.")
    if not 1 <= result["start_line"] <= result["total_lines"]:
        raise _inconsistent("start_line hors de [1, total_lines].")
    text_bytes = result["text"].encode("utf-8")
    lines = result["text"].split("\n")
    if result["end_line"] != result["start_line"] + len(lines) - 1:
        raise _inconsistent(
            "end_line contredit le nombre de lignes du texte projeté."
        )
    if result["end_line"] > result["total_lines"]:
        raise _inconsistent("end_line dépasse total_lines.")
    if len(lines) > MAX_READ_LINES:
        raise _inconsistent(
            f"fenêtre de {len(lines)} lignes dépasse la borne {MAX_READ_LINES}."
        )
    if result["start_byte"] < 0:
        raise _inconsistent("start_byte négatif.")
    if result["end_byte"] - result["start_byte"] != len(text_bytes):
        raise _inconsistent("la plage d'octets ne correspond pas au texte.")
    if digest(text_bytes) != result["slice_sha256"]:
        raise _inconsistent("slice_sha256 ne correspond pas au texte renvoyé.")
    return lines


def verify_read_identity(result: dict, *, project: str, commit: str, path: str) -> None:
    """La réponse doit être celle du projet/commit/chemin demandés, pas d'un autre."""
    if result.get("project") != project:
        raise WindowRefusal(
            "READ_RESULT_PROJECT_MISMATCH",
            f"projet {result.get('project')!r} ≠ {project!r} demandé.",
        )
    if result.get("commit") != commit:
        raise WindowRefusal(
            "READ_RESULT_COMMIT_MISMATCH",
            f"commit {result.get('commit')!r} ≠ {commit!r} épinglé pour la demande.",
        )
    if result.get("path") != path:
        raise WindowRefusal(
            "READ_RESULT_PATH_MISMATCH",
            f"réponse du chemin {result.get('path')!r} ≠ {path!r} demandé.",
        )


def _check_against_truth(result: dict, truth: bytes, lines: list[str]) -> None:
    """Recalcul indépendant depuis les octets sources réels du blob."""
    if digest(truth) != result["blob_sha256"]:
        raise WindowRefusal(
            "READ_SOURCE_BLOB_MISMATCH",
            "les octets sources fournis ne sont pas le blob annoncé (dérive).",
        )
    raw_lines = truth.split(b"\n")
    if truth.endswith(b"\n") and raw_lines and raw_lines[-1] == b"":
        raw_lines = raw_lines[:-1]
    if len(raw_lines) != result["total_lines"]:
        raise WindowRefusal(
            "READ_SOURCE_TOTAL_LINES_MISMATCH",
            f"total_lines annoncé {result['total_lines']} ≠ "
            f"{len(raw_lines)} lignes réellement présentes dans la source.",
        )
    start_idx = result["start_line"] - 1
    expected_start = sum(len(part) + 1 for part in raw_lines[:start_idx])
    expected_slice = b"\n".join(raw_lines[start_idx : result["end_line"]])
    if (
        result["start_byte"] != expected_start
        or result["end_byte"] != expected_start + len(expected_slice)
    ):
        raise WindowRefusal(
            "READ_SOURCE_BYTE_RANGE_MISMATCH",
            "la plage d'octets annoncée ne correspond pas à la fenêtre réelle de la source.",
        )
    if expected_slice.decode("utf-8", errors="strict") != result["text"]:
        raise WindowRefusal(
            "READ_SOURCE_TEXT_MISMATCH",
            "le texte projeté diffère des lignes réelles de la source.",
        )


def project_read_window(
    result: dict,
    *,
    project: str,
    commit: str,
    path: str,
    truth: bytes | None = None,
    max_lines: int | None = None,
) -> dict:
    """Valider la réponse read() du contrat puis projeter la fenêtre exacte.

    Conserve l'identité (commit, chemin, blob) et les limites de lignes ;
    ``truth`` (octets réels du blob, si fournis) déclenche un recalcul
    indépendant des totaux et plages. N'effectue AUCUN accès : pur contrôle.
    """
    lines = _structural_lines(result)
    verify_read_identity(result, project=project, commit=commit, path=path)
    if truth is not None:
        _check_against_truth(result, truth, lines)
    return {
        "tool": "read",
        "project": result["project"],
        "commit": result["commit"],
        "path": result["path"],
        "blob_oid": result["blob_oid"],
        "blob_sha256": result["blob_sha256"],
        "start_line": result["start_line"],
        "end_line": result["end_line"],
        "n_lines": len(lines),
        "max_lines_requested": max_lines,
        "clamped": None if max_lines is None else len(lines) < max_lines,
        "total_lines": result["total_lines"],
        "start_byte": result["start_byte"],
        "end_byte": result["end_byte"],
        "slice_sha256": result["slice_sha256"],
        "text": result["text"],
        "lines": lines,
    }


def read_window(
    reader: ReadOnlyGitProject,
    path: str,
    *,
    start_line: int = MIN_START_LINE,
    max_lines: int = MAX_READ_LINES,
    truth: bytes | None = None,
) -> dict:
    """Fenêtre de lecture projetée au commit épinglé du lecteur.

    Ordre fermé : bornes de fenêtre → chemin autorisé → lecture native
    (``ReadOnlyGitProject.read``, seul chemin vers Git local) → contrôle
    d'identité et de cohérence → projection. Toute violation lève
    ``WindowRefusal`` (contrôle candidat) ou ``MissionRefusal`` (contrat natif),
    sans jamais renvoyer de contenu.
    """
    check_window(start_line, max_lines)
    if not isinstance(path, str) or not is_safe_git_path(path):
        raise WindowRefusal("WINDOW_PATH_REFUSED", f"chemin refusé par le contrat : {path!r}")
    result = reader.read(path, start_line, max_lines)
    return project_read_window(
        result,
        project=reader.project_id,
        commit=reader.commit,
        path=path,
        truth=truth,
        max_lines=max_lines,
    )
