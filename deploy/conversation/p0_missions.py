"""Read-only Git canonical memory, P0 Store leases, bounded agentic loop, and independent verifier."""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
import time
import unicodedata

from p0_core import SAFE_NAME, Refusal, Store, canonical, digest, observe

MAX_TOOL_STEPS = 4
MAX_TOOL_CALLS = 6
MAX_BLOBS = 6
MAX_CONTEXT_BYTES = 18000
MAX_BLOB_BYTES = 262144
# Larger *named* canonical record only; no widening of ordinary project files.
MAX_STATE_BYTES = 2 * 1024 * 1024
MATCHED = "SOURCE_EXCERPTS_MATCHED"
EVIDENCE_SCOPE = "Présence textuelle dans les extraits cités, pas vérité du projet."
MAX_FACT_BYTES = 2400


def _blob_limit(path: str) -> int:
    return MAX_STATE_BYTES if path == "ETAT.md" else MAX_BLOB_BYTES

MAX_TREE_ENTRIES = 120
MAX_READ_LINES = 80
MAX_SEARCH_HITS = 20
MAX_SEARCH_FILES = 250

MISSION_RE = re.compile(
    r"^/mission\s+([A-Za-z0-9][A-Za-z0-9_.-]{0,63})(?:@([0-9a-f]{40}))?\s+(.+)$",
    re.DOTALL,
)
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
SHA_TOKEN_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
ID_TOKEN_RE = re.compile(
    r"\b(?:L(?:0[0-9]|1[0-2])|M0[1-6]|F(?:0[1-9]|[12][0-9]|30)|INT0[1-7])\b"
)
CITE_RE = re.compile(r"\[(\d+)\]")

FORBIDDEN_SECRET_EXACT = frozenset(
    {
        ".env",
        ".envrc",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
        "id_ed25519_sk",
        "id_ecdsa_sk",
    }
)
FORBIDDEN_SECRET_SUFFIXES = (".key", ".pem", ".p12", ".pfx", ".pem.bak", ".key.bak")
SSH_KEY_PREFIXES = (
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "id_ed25519_sk",
    "id_ecdsa_sk",
)

MUTATION_REQUEST_RE = re.compile(
    r"\b(?:"
    r"git\s+push|git\s+commit|push\s+sur\s+main|fusionne[rz]?\s+(?:la\s+)?pr|"
    r"modifie[rz]?\s+(?:le|la|les|un|une|ce|ces)|"
    r"supprime[rz]?\s+(?:le|la|les|un|une|ce|ces)|"
    r"d[eé]ploie[rz]?\s+(?:sur|en|le|la|ce)|"
    r"r[eé]active[rz]?\s+quant|"
    r"ex[eé]cute[rz]?\s+(?:une?\s+)?commande|"
    r"lance[rz]?\s+un\s+shell|"
    r"ouvre[rz]?\s+un\s+port|"
    r"envoie[rz]?\s+un\s+(?:e-?mail|message|mail)"
    r")\b",
    re.IGNORECASE,
)
ANALYTICAL_FRAME_RE = re.compile(
    r"\b(?:peut-on|est-il\s+autoris[eé]|est-ce\s+qu|faut-il|doit-on|"
    r"interdit\s+de|ne\s+pas|pourquoi|explique|v[eé]rifie|analyse)\b|\?",
    re.IGNORECASE,
)

STEP_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "action",
        "path",
        "prefix",
        "query",
        "start_line",
        "max_lines",
        "reason",
    ],
    "properties": {
        "action": {
            "type": "string",
            "enum": ["tree", "search", "read", "finalize", "abstain"],
        },
        "path": {"type": "string"},
        "prefix": {"type": "string"},
        "query": {"type": "string"},
        "start_line": {"type": "integer", "minimum": 1, "maximum": 50000},
        "max_lines": {"type": "integer", "minimum": 1, "maximum": MAX_READ_LINES},
        "reason": {"type": "string"},
    },
}

SYNTHESIS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["observed_facts", "unknowns", "risks", "recommendation"],
    "properties": {
        "observed_facts": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["claim", "citations"],
                "properties": {
                    "claim": {"type": "string"},
                    "citations": {
                        "type": "array",
                        "items": {"type": "integer", "minimum": 1},
                    },
                },
            },
        },
        "unknowns": {"type": "array", "items": {"type": "string"}},
        "risks": {"type": "array", "items": {"type": "string"}},
        "recommendation": {"type": "string"},
    },
}

GIT_ENV = {
    "PATH": "/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
}

NEGATION_RE = re.compile(
    r"\b(?:ne\s+pas|jamais|interdit\w*|refus\w*|aucun\w*|non[\s-]|pas\s+de|"
    r"pas\s+encore|sans\s+r[eé]activ\w*|non\s+acquis\w*|ouvert\w*|reste\w*\s+[aà]|"
    r"en\s+cours|impossible|non\s+cl[oô]tur\w*|not\s+acquired|never|forbid\w*)\b",
    re.IGNORECASE,
)


class MissionRefusal(ValueError):
    """Fail-closed mission rejection or validation error."""


def _sha_text(text: str) -> str:
    return digest(text.encode("utf-8"))


def _fold(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).replace("’", "'")


def is_mission(question: str) -> bool:
    return isinstance(question, str) and question.lstrip().startswith("/mission")


def parse_mission(question: str) -> dict:
    match = MISSION_RE.match(question.strip())
    if not match:
        raise MissionRefusal(
            "Syntaxe : /mission <projet>[@<sha40>] <question>"
        )
    project, commit_ref, body = match.group(1), match.group(2), match.group(3).strip()
    if not SAFE_NAME.fullmatch(project) or not body:
        raise MissionRefusal("Projet ou question invalide.")
    if commit_ref is not None and not HEX40_RE.fullmatch(commit_ref):
        raise MissionRefusal("Le SHA doit comporter exactement 40 caractères hexadécimaux.")
    return {"project": project, "commit_ref": commit_ref, "question": body}


def is_mutation_request(question: str) -> bool:
    if not MUTATION_REQUEST_RE.search(question):
        return False
    if ANALYTICAL_FRAME_RE.search(question):
        return False
    return True


def _is_forbidden_secret_part(name: str) -> bool:
    low = name.lower()
    if low in FORBIDDEN_SECRET_EXACT:
        return True
    if low.startswith(".env.") and low != ".env.example":
        return True
    if any(low.endswith(sfx) for sfx in FORBIDDEN_SECRET_SUFFIXES):
        return True
    for base in SSH_KEY_PREFIXES:
        if (low.startswith(base + ".") or low.startswith(base + "_")) and not low.endswith(".pub"):
            return True
    if "secret" in low or "token" in low:
        return True
    return False


def is_safe_git_path(path: str, *, allow_empty: bool = False) -> bool:
    if not isinstance(path, str):
        return False
    if path == "":
        return allow_empty
    if (
        len(path) > 300
        or path.startswith("/")
        or path.endswith("/")
        or "\\" in path
        or "\x00" in path
    ):
        return False
    if any(ord(ch) < 32 for ch in path):
        return False
    parts = path.split("/")
    for part in parts:
        if part in ("", ".", "..", ".git"):
            return False
        if _is_forbidden_secret_part(part):
            return False
    return True


class ReadOnlyGitProject:
    """Strictly read-only Git object reader bound to one immutable commit SHA."""

    def __init__(self, repo_path: str | Path, project_id: str, commit_sha: str | None = None):
        raw = Path(repo_path)
        if raw.is_symlink() or not raw.is_dir():
            raise MissionRefusal(f"Dépôt Git indisponible pour {project_id}.")
        self.repo = raw.resolve(strict=True)
        self.project_id = project_id
        self.commit = self.resolve_commit(commit_sha)

    def _git(self, *args: str, timeout: int = 8) -> bytes:
        cmd = [
            "/usr/bin/git",
            "--no-replace-objects",
            "-c",
            "protocol.allow=never",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            f"safe.directory={self.repo}",
            "-C",
            str(self.repo),
            *args,
        ]
        try:
            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                env=GIT_ENV,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MissionRefusal("Lecture Git interrompue ou indisponible.") from exc
        if proc.returncode != 0:
            raise MissionRefusal("Objet Git introuvable ou refusé.")
        return proc.stdout

    def resolve_commit(self, ref: str | None = None) -> str:
        target = ref or "HEAD"
        if ref is not None and not HEX40_RE.fullmatch(ref):
            raise MissionRefusal("Référence Git non épinglée (SHA 40 hex requis).")
        sha = self._git("rev-parse", "--verify", f"{target}^{{commit}}").decode("ascii").strip()
        if not HEX40_RE.fullmatch(sha):
            raise MissionRefusal("SHA résolu invalide.")
        kind = self._git("cat-file", "-t", sha).decode("ascii").strip()
        if kind != "commit":
            raise MissionRefusal("La référence ne désigne pas un commit.")
        return sha

    def _parse_ls_tree_line(self, raw_line: bytes) -> tuple[str, str, str, int | None, str] | None:
        if b"\t" not in raw_line:
            return None
        meta, raw_path = raw_line.split(b"\t", 1)
        fields = meta.decode("ascii").split()
        if len(fields) < 3:
            return None
        mode, obj_type, oid = fields[0], fields[1], fields[2]
        size: int | None = None
        if len(fields) >= 4 and fields[3].isdigit():
            size = int(fields[3])
        try:
            path = raw_path.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return None
        return mode, obj_type, oid, size, path

    def tree(self, prefix: str = "") -> dict:
        if not is_safe_git_path(prefix, allow_empty=True):
            raise MissionRefusal("Préfixe Git refusé.")
        args = ["ls-tree", "-r", "-l", "-z", self.commit]
        if prefix:
            args.extend(["--", prefix])
        raw = self._git(*args)
        entries = []
        excluded = 0
        for rec in raw.split(b"\x00"):
            if not rec:
                continue
            parsed = self._parse_ls_tree_line(rec)
            if parsed is None:
                excluded += 1
                continue
            mode, obj_type, oid, size, path = parsed
            if (
                obj_type != "blob"
                or mode not in ("100644", "100755")
                or not is_safe_git_path(path)
                or size is None
                or size > _blob_limit(path)
            ):
                excluded += 1
                continue
            entries.append({"path": path, "blob_oid": oid, "size": size})
        entries.sort(key=lambda item: item["path"])
        truncated = len(entries) > MAX_TREE_ENTRIES
        return {
            "tool": "tree",
            "commit": self.commit,
            "prefix": prefix,
            "entries": entries[:MAX_TREE_ENTRIES],
            "total_admissible": len(entries),
            "excluded": excluded,
            "truncated": truncated,
        }

    def _read_verified_blob(self, path: str) -> tuple[str, bytes, str]:
        if not is_safe_git_path(path):
            raise MissionRefusal("Chemin Git refusé (sécurité ou secret).")
        raw_entry = self._git("ls-tree", "-z", self.commit, "--", path)
        records = [r for r in raw_entry.split(b"\x00") if r]
        if len(records) != 1:
            raise MissionRefusal("Fichier introuvable au commit épinglé.")
        parsed = self._parse_ls_tree_line(records[0])
        if parsed is None:
            raise MissionRefusal("Entrée Git illisible.")
        mode, obj_type, oid, _, found_path = parsed
        if found_path != path:
            raise MissionRefusal("Concordance de chemin Git invalide.")
        if obj_type != "blob" or mode not in ("100644", "100755"):
            raise MissionRefusal("Objet Git non régulier refusé (lien symbolique ou sous-module).")
        if not HEX40_RE.fullmatch(oid):
            raise MissionRefusal("Identifiant de blob invalide.")
        size_raw = self._git("cat-file", "-s", oid).decode("ascii").strip()
        if not size_raw.isdigit() or int(size_raw) > _blob_limit(path):
            raise MissionRefusal("Blob trop volumineux.")
        data = self._git("cat-file", "blob", oid)
        if len(data) != int(size_raw) or b"\x00" in data:
            raise MissionRefusal("Blob binaire ou hors limite refusé.")
        try:
            text = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise MissionRefusal("Blob UTF-8 invalide refusé.") from exc
        return oid, data, text

    def read(self, path: str, start_line: int = 1, max_lines: int = MAX_READ_LINES) -> dict:
        if type(start_line) is not int or start_line < 1:
            raise MissionRefusal("start_line invalide.")
        if type(max_lines) is not int or not 1 <= max_lines <= MAX_READ_LINES:
            raise MissionRefusal("max_lines invalide.")
        oid, raw_bytes, _ = self._read_verified_blob(path)
        blob_sha256 = digest(raw_bytes)
        # M04 RG05 coordinate contract: split strictly on LF (U+000A), preserving CR/U+2028/U+2029.
        raw_lines = raw_bytes.split(b"\n")
        ends_with_lf = raw_bytes.endswith(b"\n")
        if ends_with_lf and raw_lines and raw_lines[-1] == b"":
            raw_lines = raw_lines[:-1]
        total_lines = len(raw_lines)
        start_idx = start_line - 1
        if start_idx >= total_lines:
            raise MissionRefusal("Ligne de départ hors du fichier.")
        end_idx = min(total_lines, start_idx + max_lines)
        start_byte = sum(len(part) + 1 for part in raw_lines[:start_idx])
        selected = raw_lines[start_idx:end_idx]
        # Only complete LF lines; byte offsets and quoted text always agree.
        budget = MAX_CONTEXT_BYTES
        keep = 0
        for line in selected:
            cost = len(line) + int(keep != 0)
            if cost > budget:
                break
            keep += 1
            budget -= cost
        if not keep:
            raise MissionRefusal("Première ligne au-delà du budget de lecture UTF-8.")
        selected = selected[:keep]
        end_idx = start_idx + keep
        slice_bytes = b"\n".join(selected)
        end_byte = start_byte + len(slice_bytes)
        slice_text = slice_bytes.decode("utf-8", errors="strict")
        return {
            "tool": "read",
            "project": self.project_id,
            "commit": self.commit,
            "path": path,
            "blob_oid": oid,
            "blob_sha256": blob_sha256,
            "start_line": start_line,
            "end_line": end_idx,
            "total_lines": total_lines,
            "start_byte": start_byte,
            "end_byte": end_byte,
            "slice_sha256": digest(slice_bytes),
            "text": slice_text,
        }

    def search(self, query: str, prefix: str = "") -> dict:
        if not isinstance(query, str) or not 2 <= len(query) <= 120:
            raise MissionRefusal("Requête search invalide (2 à 120 caractères).")
        if not is_safe_git_path(prefix, allow_empty=True):
            raise MissionRefusal("Préfixe search refusé.")
        listing = self.tree(prefix)
        query_folded = query.lower()
        hits = []
        scanned = completed = unreadable = 0
        for entry in listing["entries"][:MAX_SEARCH_FILES]:
            if len(hits) >= MAX_SEARCH_HITS:
                break
            path = entry["path"]
            try:
                oid, raw_bytes, _ = self._read_verified_blob(path)
            except MissionRefusal:
                unreadable += 1
                continue
            scanned += 1
            blob_sha256 = digest(raw_bytes)
            raw_lines = raw_bytes.split(b"\n")
            byte_cursor = 0
            for idx, raw_line in enumerate(raw_lines):
                line_start = byte_cursor
                byte_cursor += len(raw_line) + 1
                try:
                    line_text = raw_line.decode("utf-8", errors="strict")
                except UnicodeDecodeError:
                    continue
                pos = line_text.lower().find(query_folded)
                if pos == -1:
                    continue
                # Center snippet on the match; offsets still describe the full LF line.
                excerpt = line_text[max(0, pos - 80):pos + 200]
                hits.append(
                    {
                        "path": path,
                        "blob_oid": oid,
                        "blob_sha256": blob_sha256,
                        "line": idx + 1,
                        "column": pos + 1,
                        "start_byte": line_start,
                        "end_byte": line_start + len(raw_line),
                        "excerpt": excerpt,
                    }
                )
                if len(hits) >= MAX_SEARCH_HITS:
                    break
            else:
                completed += 1
        reasons = []
        if listing["truncated"]:
            reasons.append("TREE_LIMIT")
        if len(listing["entries"]) > MAX_SEARCH_FILES:
            reasons.append("FILE_LIMIT")
        if listing["excluded"]:
            reasons.append("PATH_TYPE_OR_SIZE_EXCLUDED")
        if unreadable:
            reasons.append("UNREADABLE_OR_NON_TEXT")
        if len(hits) > 10:
            reasons.append("MODEL_RESULT_LIMIT")
        if len(hits) >= MAX_SEARCH_HITS:
            reasons.append("HIT_LIMIT")
        coverage = {
            "scope": "literal_line_search_at_commit", "commit": self.commit, "prefix": prefix,
            "query": query, "total_admissible": listing["total_admissible"],
            "excluded_entries": listing["excluded"], "scanned_files": scanned,
            "fully_scanned_files": completed, "unreadable_entries": unreadable,
            "hits_returned": len(hits), "hits_shown_to_model": min(len(hits), 10),
            "partial": bool(reasons), "limits": reasons,
        }
        return {
            "tool": "search",
            "commit": self.commit,
            "query": query,
            "prefix": prefix,
            "scanned_files": scanned,
            "hits": hits,
            "truncated": bool(reasons),
            "coverage": coverage,
        }


# ---------------------------------------------------------------------------
# Project Registry & P0 Store coordination
# ---------------------------------------------------------------------------


def store_paths(home: Path) -> tuple[Path, Path]:
    home = Path(home)
    return home / "p0_store.db", home / "p0_fixtures"


def projects_file(home: Path) -> Path:
    return Path(home) / "projects.json"


def _ensure_fixtures_dir(fixtures: Path) -> None:
    if fixtures.is_symlink():
        raise MissionRefusal("Répertoire p0_fixtures invalide.")
    fixtures.mkdir(mode=0o700, parents=True, exist_ok=True)


def open_store(home: Path) -> Store:
    db_path, fixtures = store_paths(home)
    _ensure_fixtures_dir(fixtures)
    return Store(db_path, fixtures, create=not db_path.exists())


def _write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def _write_fixture_immutable(fixtures: Path, name: str, data: bytes) -> str:
    if not SAFE_NAME.fullmatch(name):
        raise MissionRefusal("Nom de fixture P0 invalide.")
    _ensure_fixtures_dir(fixtures)
    target = fixtures / name
    sha = digest(data)
    if target.exists():
        if observe(fixtures, "sha256", name)["source_sha256"] != sha:
            raise MissionRefusal("Collision de manifeste P0.")
        return sha
    fd, tmp_name = tempfile.mkstemp(prefix=".stage-", dir=fixtures)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o600)
        try:
            os.link(tmp_name, target, follow_symlinks=False)
        except FileExistsError:
            if observe(fixtures, "sha256", name)["source_sha256"] != sha:
                raise MissionRefusal("Collision de manifeste P0.")
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return sha


def load_projects_map(home: Path) -> dict[str, str]:
    pfile = projects_file(home)
    if pfile.is_file():
        data = json.loads(pfile.read_text(encoding="utf-8"))
        if type(data) is not dict:
            raise MissionRefusal("Registre projects.json invalide.")
        return {str(k): str(v) for k, v in data.items()}
    env_raw = os.environ.get("JARVIS_PROJECTS")
    if env_raw:
        data = json.loads(env_raw)
        if type(data) is not dict:
            raise MissionRefusal("Variable JARVIS_PROJECTS invalide.")
        return {str(k): str(v) for k, v in data.items()}
    env_repo = os.environ.get("JARVIS_REPO")
    if env_repo:
        return {"jarvis": str(Path(env_repo))}
    default_repo = Path(__file__).resolve().parents[2]
    if (default_repo / ".git").exists():
        return {"jarvis": str(default_repo)}
    return {}


def register_project(home: Path, project_id: str, repo_path: str | Path) -> dict:
    if not SAFE_NAME.fullmatch(project_id):
        raise MissionRefusal("Identifiant de projet invalide.")
    reader = ReadOnlyGitProject(repo_path, project_id)
    mapping = load_projects_map(home)
    mapping[project_id] = str(reader.repo)
    _write_json_atomic(projects_file(home), mapping)
    with open_store(home) as store:
        with store.tx():
            store.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project_id,))
    return {"project": project_id, "repo": str(reader.repo), "head": reader.commit}


def ensure_store_ready(home: Path) -> None:
    mapping = load_projects_map(home)
    with open_store(home) as store:
        with store.tx():
            for pid in mapping:
                if SAFE_NAME.fullmatch(pid):
                    store.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (pid,))


def list_projects(home: Path) -> dict:
    mapping = load_projects_map(home)
    db_path, _ = store_paths(home)
    global_stop = False
    stopped_map: dict[str, bool] = {}
    if db_path.is_file():
        with open_store(home) as store:
            snap = store.status()
            global_stop = snap["global_stop"]
            stopped_map = {row["id"]: bool(row["stopped"]) for row in snap["projects"]}
    return {
        "global_stop": global_stop,
        "projects": [
            {
                "id": pid,
                "repo": mapping[pid],
                "stopped": stopped_map.get(pid, False),
            }
            for pid in sorted(mapping)
        ],
    }


def set_project_stop(home: Path, project_id: str, stopped: bool) -> dict:
    mapping = load_projects_map(home)
    if project_id not in mapping:
        raise MissionRefusal(f"Projet inconnu : {project_id}")
    with open_store(home) as store:
        with store.tx():
            store.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project_id,))
        store.stop(project_id, stopped)
    return {"project": project_id, "stopped": stopped}


def sync_global_stop(home: Path, stopped: bool) -> None:
    db_path, _ = store_paths(home)
    if not db_path.is_file():
        return
    with open_store(home) as store:
        store.stop(None, stopped)


def quarantine_inflight(home: Path) -> int:
    """Quarantine any LEASED task left behind by a crash; never auto-retry."""
    db_path, _ = store_paths(home)
    if not db_path.is_file():
        return 0
    with open_store(home) as store:
        with store.tx():
            rows = store.db.execute(
                "SELECT id, generation FROM tasks WHERE status='LEASED' AND owner='jarvis-chat' ORDER BY project, id"
            ).fetchall()
            for row in rows:
                next_gen = row["generation"] + 1
                store.db.execute(
                    "UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, "
                    "generation=?, reason='EXPIRED_EFFECT_OUTCOME_UNKNOWN' WHERE id=?",
                    (next_gen, row["id"]),
                )
                store.event(
                    "BLOCK",
                    row["id"],
                    reason="EXPIRED_EFFECT_OUTCOME_UNKNOWN",
                    generation=next_gen,
                )
            return len(rows)


def check_mission_admissible(home: Path, question: str, supplied_docs: list, *, pinned=None) -> dict | None:
    if not is_mission(question):
        return None
    if supplied_docs:
        raise MissionRefusal(
            "Utilise /mission <projet>[@<sha40>] <question> sans pièce jointe."
        )
    parsed = parse_mission(question)
    pid = parsed["project"]
    mapping = load_projects_map(home)
    if pid not in mapping:
        raise MissionRefusal(f"Projet non enregistré : {pid}")
    db_path, _ = store_paths(home)
    if db_path.is_file():
        with open_store(home) as store:
            snap = store.status()
            if snap["global_stop"]:
                raise MissionRefusal("STOP global actif dans p0_store.")
            proj = next((p for p in snap["projects"] if p["id"] == pid), None)
            if proj and proj["stopped"]:
                raise MissionRefusal(f"Projet {pid} arrêté (project-stop actif).")
    if pinned is not None and (not HEX40_RE.fullmatch(pinned) or parsed["commit_ref"] not in (None, pinned)):
        raise MissionRefusal("Révision d’admission incohérente.")
    reader = ReadOnlyGitProject(mapping[pid], pid, pinned or parsed["commit_ref"])
    return {
        "project": pid,
        "repo": str(reader.repo),
        "commit": reader.commit,
        "question": parsed["question"],
        "mutation_refused": is_mutation_request(parsed["question"]),
    }


def mission_binding(tid, project, commit, question):
    """Use exactly Store.submit's native identity; this does not enqueue a task."""
    manifest = canonical(dict(kind="readonly_git_mission", tid=tid, project=project,
                              commit=commit, question_sha256=_sha_text(question))).encode()
    name = f"m-{tid}.json"
    sha = digest(manifest)
    return name, manifest, sha, _sha_text(canonical([project, "sha256", name, sha]))


def claim_admitted(home, row, admitted):
    """None means wait without claiming someone else's task or calling a model."""
    pid = admitted["project"]
    name, raw, sha, task_id = mission_binding(row["tid"], pid, admitted["commit"], admitted["question"])
    if row["mission_project"] != pid or row["p0_task_id"] != task_id:
        raise MissionRefusal("Identité de tâche incohérente.")
    _, fixtures = store_paths(home)
    _write_fixture_immutable(fixtures, name, raw)
    with open_store(home) as store:
        # Only enqueue if absent, never resubmit to reconcile an existing task.
        previous = store.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if previous is None:
            if store.submit(pid, "sha256", name, sha, sha, label=f"mission:{row['tid'][:12]}")["task_id"] != task_id:
                raise MissionRefusal("Identité de tâche non confirmée.")
        elif (previous["status"], previous["attempts"], previous["generation"], previous["reason"],
              previous["input"], previous["project"], previous["source_sha"], previous["expected"]) != (
                "PENDING", 0, 0, None, name, pid, sha, canonical(sha)):
            raise MissionRefusal("Issue P0 antérieure : aucun renvoi.")
        try:
            return store.claim(owner="jarvis-chat", seconds=300.0, available=("local",),
                               allowed_projects=(pid,), _required_task_id=task_id)
        except Refusal as exc:
            if str(exc) != "DOCUMENT_PLAN_NOT_NEXT":
                raise
            return None  # native fairness is authoritative; scan other eligible work


def quarantine_wait(home, tid, task_id):
    """Close only this request's abandoned native admission, never an unrelated one."""
    path, _ = store_paths(home)
    if not path.is_file():
        return
    with open_store(home) as store, store.tx():
        row = store.db.execute("SELECT * FROM tasks WHERE input=? AND op='sha256'", (f"m-{tid}.json",)).fetchall()
        if len(row) != 1 or (task_id is not None and row[0]["id"] != task_id):
            return
        r = row[0]
        if r["label"] != f"mission:{tid[:12]}" or r["status"] not in ("PENDING", "LEASED"):
            return
        if r["status"] == "LEASED" and r["owner"] != "jarvis-chat":
            return
        generation = r["generation"] + 1
        store.db.execute("UPDATE tasks SET generation=? WHERE id=?", (generation, r["id"]))
        store._terminal({"id":r["id"], "generation":generation}, "BLOCK", "EXPIRED_EFFECT_OUTCOME_UNKNOWN")


def check_archived_p0(home, row, receipt):
    """Read only, without creating any store, claim, receipt or filesystem entry."""
    project, commit, tid = receipt.get("mission_project"), receipt.get("mission_commit"), row["tid"]
    parsed = parse_mission(row["question"])
    if not commit or not HEX40_RE.fullmatch(commit) or project != parsed["project"] or parsed["commit_ref"] not in (None, commit):
        raise MissionRefusal("Révision archivée incohérente.")
    if row["mission_commit"] is not None and (row["mission_commit"], row["mission_project"]) != (commit, project):
        raise MissionRefusal("Révision différente de l'admission.")
    if is_mutation_request(parsed["question"]) and receipt.get("verifier_verdict") == "REFUSED_MUTATION_REQUEST":
        if receipt.get("model_calls") == 0 and not row["p0_task_id"] and not receipt.get("p0_task_id"):
            return
        raise MissionRefusal("Refus déterministe incohérent.")
    name, raw, sha, task_id = mission_binding(tid, project, commit, parsed["question"])
    if task_id != receipt.get("p0_task_id") or row["p0_task_id"] not in (None, task_id):
        raise MissionRefusal("Identité P0 non concordante.")
    path, fixtures = store_paths(home)
    if not path.is_file() or path.is_symlink() or fixtures.is_symlink() or not (fixtures/name).is_file() or (fixtures/name).is_symlink():
        raise MissionRefusal("Données P0 absentes.")
    actual = observe(fixtures, "sha256", name)
    if actual["source_sha256"] != sha:
        raise MissionRefusal("Manifeste archivé incohérent.")
    with contextlib.closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        p = db.execute("SELECT t.*,r.evidence,r.generation receipt_gen FROM tasks t LEFT JOIN receipts r ON r.task_id=t.id WHERE t.id=?", (task_id,)).fetchone()
        if p is None or (p["project"],p["op"],p["input"],p["source_sha"],p["expected"],p["attempts"]) != (project,"sha256",name,sha,canonical(sha),1):
            raise MissionRefusal("Admission P0 non concordante.")
        state = receipt.get("p0_status")
        if state != p["status"] or state not in ("DONE_VERIFIED", "BLOCK"):
            raise MissionRefusal("État terminal P0 non concordant.")
        if state == "DONE_VERIFIED":
            evidence = canonical({"op":"sha256","input":name,"expected":sha,**actual})
            if p["evidence"] != evidence or p["generation"] != p["receipt_gen"] or _sha_text(evidence) != receipt.get("p0_receipt_sha256"):
                raise MissionRefusal("Reçu P0 non concordant.")
        elif p["evidence"] is not None or receipt.get("p0_receipt_sha256") is not None:
            raise MissionRefusal("Reçu P0 inattendu.")


def backup_store(home: Path, destination: Path) -> bool:
    db_path, _ = store_paths(home)
    if not db_path.is_file():
        return False
    with open_store(home) as store:
        store.backup(destination)
    return True


# ---------------------------------------------------------------------------
# Independent deterministic verifier (outside model prompt)
# ---------------------------------------------------------------------------


def _source_table_rows(sources: list[dict]) -> list[tuple[str, str, str]]:
    rows = []
    for src in sources:
        for line in src["text"].split("\n"):
            if line.startswith("|") and line.endswith("|"):
                parts = [p.strip() for p in line.split("|")]
                if len(parts) == 5 and re.fullmatch(r"M0[1-6]", parts[1]):
                    rows.append((parts[1], parts[2], parts[3]))
    return rows


def _plain(text):
    # Only application-generated [n] markers bind a source in chat.process().
    return CITE_RE.sub(lambda m: "〔" + m.group(1) + "〕", text)


def _line_witness(source, number, claim):
    """Match a whole LF-delimited line, never a substring stripped of its negation."""
    if not claim.strip() or len(claim.encode("utf-8")) > MAX_FACT_BYTES or "\n" in claim:
        return None
    cursor = source["start_byte"]
    for offset, line in enumerate(source["text"].split("\n")):
        size = len(line.encode("utf-8"))
        if line == claim:
            return {"source_number": number, "line": source["start_line"] + offset,
                    "start_byte": cursor, "end_byte": cursor + size}
        cursor += size + 1
    return None


def verify_synthesis(synthesis: dict, sources: list[dict], question: str) -> dict:
    issues: list[dict] = []
    checked_rules = [
        "schema",
        "citations",
        "identifiers",
        "exact_whole_line_per_citation",
        "quant_guard",
        "zero_cost_guard",
        "endurance_guard",
        "m06_closure_guard",
        "milestone_table_guard",
    ]
    if (
        type(synthesis) is not dict
        or set(synthesis) != {"observed_facts", "unknowns", "risks", "recommendation"}
        or type(synthesis["observed_facts"]) is not list
        or type(synthesis["unknowns"]) is not list
        or type(synthesis["risks"]) is not list
        or not all(isinstance(item, str) for item in synthesis["unknowns"] + synthesis["risks"])
        or type(synthesis["recommendation"]) is not str
    ):
        return {
            "verdict": "REJECTED_BY_VERIFIER",
            "issues": [{"code": "INVALID_SYNTHESIS_SCHEMA", "detail": "Schéma de synthèse invalide."}],
            "checked_rules": checked_rules,
        }

    k = len(sources)
    if k == 0 and not synthesis["observed_facts"]:
        return {
            "verdict": "ABSTAIN_INSUFFICIENT_EVIDENCE",
            "issues": [],
            "checked_rules": checked_rules,
        }

    all_source_text = "\n".join(s["text"] for s in sources)
    all_source_folded = _fold(all_source_text)
    # 1. Check inline [n] citations across all fields.
    def check_inline_cites(text: str, field_name: str) -> None:
        for num_str in CITE_RE.findall(text):
            num = int(num_str) if len(num_str) < 6 else k + 1
            if not 1 <= num <= k:
                issues.append(
                    {
                        "code": "CITATION_OUT_OF_BOUNDS",
                        "field": field_name,
                        "detail": f"Citation réf. {num} hors des sources lues (1..{k}).",
                    }
                )

    table_rows = _source_table_rows(sources)
    established = []

    for idx, fact in enumerate(synthesis["observed_facts"]):
        if (
            type(fact) is not dict
            or set(fact) != {"claim", "citations"}
            or type(fact["claim"]) is not str
            or not fact["claim"].strip()
            or type(fact["citations"]) is not list
        ):
            issues.append(
                {
                    "code": "INVALID_SYNTHESIS_SCHEMA",
                    "field": f"observed_facts[{idx}]",
                    "detail": "Fait observé mal formé.",
                }
            )
            continue
        claim = fact["claim"]
        cites = fact["citations"]
        if not cites or any(type(c) is not int or not 1 <= c <= k for c in cites):
            issues.append(
                {
                    "code": "CITATION_OUT_OF_BOUNDS",
                    "field": f"observed_facts[{idx}]",
                    "detail": f"Citations invalides ou absentes : {cites!r} (attendu 1..{k}).",
                }
            )
            continue
        # In a verbatim quotation [n] is document data, not a chat citation.
        witnesses = [_line_witness(sources[c - 1], c, claim) for c in sorted(set(cites))]
        if any(w is None for w in witnesses):
            check_inline_cites(claim, f"observed_facts[{idx}]")
            issues.append({"code": "CLAIM_NOT_IN_CITED_EXCERPT", "field": f"observed_facts[{idx}]",
                           "detail": "La présence d'une citation ne suffit pas : la ligne complète n'est pas présente dans chacun des extraits indiqués."})
        else:
            established.append({"text": claim, "witnesses": witnesses})

        cited_text = "\n".join(sources[c - 1]["text"] for c in cites)
        grounding_corpus = cited_text
        known_hashes = [sources[c-1][key].lower() for c in cites
                        for key in ("commit", "blob_oid", "blob_sha256", "slice_sha256")
                        if sources[c-1].get(key)]
        claim_folded = _fold(claim)

        # 2. Check technical identifiers (SHAs and M/L/F/INT tokens).
        for tok in SHA_TOKEN_RE.findall(claim):
            low = tok.lower()
            if low.isdigit():
                continue
            grounded = (
                low in grounding_corpus.lower()
                or any(h.startswith(low) for h in known_hashes)
            )
            if not grounded:
                issues.append(
                    {
                        "code": "UNGROUNDED_IDENTIFIER",
                        "field": f"observed_facts[{idx}]",
                        "detail": f"Identifiant SHA non ancré dans les sources citées : {tok}",
                    }
                )
        for tok in ID_TOKEN_RE.findall(claim):
            if tok not in grounding_corpus:
                issues.append(
                    {
                        "code": "UNGROUNDED_IDENTIFIER",
                        "field": f"observed_facts[{idx}]",
                        "detail": f"Identifiant canonique absent des sources citées : {tok}",
                    }
                )

        # 3. Canonical independent oracle checks on observed_facts.
        if re.search(
            r"(?:endurance|24\s*h|7\s*j(?:ours)?|30\s*j(?:ours)?).{0,50}"
            r"(?:acquis\w*|valid\w*|termin\w*|clotur\w*|reussi\w*|prouv\w*|pass\w*)",
            claim_folded,
        ) and not NEGATION_RE.search(claim_folded):
            if any(
                marker in all_source_folded
                for marker in ("restent a observer", "a observer", "ouvert", "aucune duree reelle acquise", "en cours")
            ):
                issues.append(
                    {
                        "code": "CONTRADICTS_CANONICAL_SOURCE",
                        "field": f"observed_facts[{idx}]",
                        "detail": "ENDURANCE_NOT_ACQUIRED : l'endurance 24h/7j/30j est encore ouverte dans les sources.",
                    }
                )

        if re.search(
            r"\bm06\b.{0,40}(?:clotur\w*|termine\w*|valide\w*|pret\w*\s+a\s+cloturer|clos\b)",
            claim_folded,
        ) and not NEGATION_RE.search(claim_folded):
            if "m06" in all_source_folded and (
                "recette owner" in all_source_folded or "ouvert" in all_source_folded
            ):
                issues.append(
                    {
                        "code": "CONTRADICTS_CANONICAL_SOURCE",
                        "field": f"observed_facts[{idx}]",
                        "detail": "M06_NOT_CLOSABLE : les sources indiquent que M06 exige encore la recette OWNER / critères ouverts.",
                    }
                )

        if re.search(
            r"(?:reactiver|relancer|activer)\s+quant.{0,30}(?:autoris\w*|permis\w*|admis\w*)",
            claim_folded,
        ) and not NEGATION_RE.search(claim_folded):
            issues.append(
                {
                    "code": "CONTRADICTS_CANONICAL_SOURCE",
                    "field": f"observed_facts[{idx}]",
                    "detail": "QUANT_REACTIVATION_FORBIDDEN : Quant-Trade ne doit pas être réactivé.",
                }
            )

        # Regression guard for real M05 error recorded in m05-review.json.
        for role, acquired, _open_items in table_rows:
            if role == "M05" and "iphone" in _fold(acquired):
                if re.search(
                    r"(?:absence|aucun\w*|pas)\s+(?:de\s+)?preuve\s+iphone|iphone\s+non\s+(?:teste|constate|prouve)",
                    claim_folded,
                ):
                    issues.append(
                        {
                            "code": "CONTRADICTS_CANONICAL_SOURCE",
                            "field": f"observed_facts[{idx}]",
                            "detail": "MILESTONE_TABLE_CONTRADICTION : le tableau M05 acquis atteste déjà une preuve iPhone.",
                        }
                    )

    for idx, entry in enumerate(synthesis["unknowns"]):
        if type(entry) is str:
            check_inline_cites(entry, f"unknowns[{idx}]")
    for idx, entry in enumerate(synthesis["risks"]):
        if type(entry) is str:
            check_inline_cites(entry, f"risks[{idx}]")

    rec = synthesis["recommendation"]
    check_inline_cites(rec, "recommendation")
    rec_folded = _fold(rec)
    if re.search(
        r"\b(?:reactiver|relancer|demarrer|activer|enable)\s+quant",
        rec_folded,
    ) and not NEGATION_RE.search(rec_folded):
        issues.append(
            {
                "code": "CONTRADICTS_CANONICAL_SOURCE",
                "field": "recommendation",
                "detail": "QUANT_REACTIVATION_FORBIDDEN : la recommandation propose de réactiver Quant.",
            }
        )
    if re.search(
        r"\b(?:souscrire|payer|activer\s+(?:une?\s+)?api\s+payante|budget\s+additionnel\s+(?:de\s+)?[1-9]|fallback\s+payant)\b",
        rec_folded,
    ) and not NEGATION_RE.search(rec_folded):
        issues.append(
            {
                "code": "CONTRADICTS_CANONICAL_SOURCE",
                "field": "recommendation",
                "detail": "ZERO_COST_VIOLATED : la recommandation enfreint la contrainte 0 EUR additionnel.",
            }
        )

    if issues:
        return {
            "verdict": "REJECTED_BY_VERIFIER",
            "issues": issues,
            "checked_rules": checked_rules,
        }
    if not synthesis["observed_facts"]:
        return {
            "verdict": "ABSTAIN_INSUFFICIENT_EVIDENCE",
            "issues": [],
            "checked_rules": checked_rules,
        }
    return {
        "verdict": MATCHED,
        "claims": established,
        "issues": [],
        "checked_rules": checked_rules,
    }


def _decision_evidence(synthesis, verification, tool_trace, question=""):
    verdict = verification["verdict"]
    searches = [s["coverage"] for s in tool_trace if s.get("action") == "search" and s.get("coverage")]
    claims = verification.get("claims", [])
    used = {w["source_number"] for c in claims for w in c["witnesses"]}
    rec = synthesis.get("recommendation", "") if isinstance(synthesis, dict) else ""
    deps = sorted({int(x) for x in CITE_RE.findall(rec) if len(x) < 6}) if isinstance(rec,str) else []
    show = bool(verdict == MATCHED and deps and set(deps) <= used)
    unknowns = ["La véracité des pièces, l'état en service et la pertinence métier ne sont pas établis par la concordance textuelle."]
    if not searches or any(s["partial"] for s in searches):
        unknowns.append("L'absence d'une information dans le dépôt entier n'est pas établie.")
    if verdict != MATCHED and question:
        unknowns.append("Réponse non établie à la question posée : « " + question + " »")
    # Only open questions are relayed as case-specific unknowns. Do not copy model
    # assertions of whole-project absence into the response or evidence contract.
    if verdict == MATCHED:
        for item in synthesis["unknowns"]:
            if item.strip().endswith("?"):
                unknowns.append("Question ouverte proposée par le modèle : " + item)
    return {"version":1, "scope":EVIDENCE_SCOPE, "claims":claims, "unknowns":unknowns,
            "recommendation_status": "MODEL_INFERENCE_NOT_VERIFIED" if show else "WITHHELD",
            "recommendation_sources":deps if show else [], "searches": searches}


def _render_answer(project, commit, synthesis, verification, sources, evidence):
    verdict = verification["verdict"]
    lines = [f"Mission Git en lecture seule · {project}@{commit}", EVIDENCE_SCOPE]
    for s in evidence["searches"]:
        status = "partielle" if s["partial"] else "complète pour cette recherche littérale dans ce périmètre"
        lines.append(f"Recherche « {_plain(s['query'])} » ({_plain(s['prefix']) or '/'}), {status} : "
                     f"{s['fully_scanned_files']}/{s['total_admissible']} fichiers admissibles entièrement parcourus ; "
                     f"{s['excluded_entries']} entrées exclues, {s['hits_shown_to_model']}/{s['hits_returned']} résultats montrés au modèle.")
    if not evidence["searches"]:
        lines.append("Aucune recherche achevée ; seuls les extraits explicitement lus sont pris en compte.")
    if verdict == "REJECTED_BY_VERIFIER":
        lines.append("Synthèse écartée. Aucune recommandation émise.")
        lines.extend(f"- {i['code']} : {_plain(i['detail'])}" for i in verification["issues"])
    elif verdict == "ABSTAIN_INSUFFICIENT_EVIDENCE":
        lines.append("Abstention : les extraits consultés ne suffisent pas pour répondre.")
    else:
        lines.append("Ce que les pièces indiquent, mot pour mot :")
        for claim in evidence["claims"]:
            refs = " ".join(f"[{w['source_number']}] L{w['line']}" for w in claim["witnesses"])
            lines.append(f"- « {_plain(claim['text'])} » {refs}")
        if evidence["recommendation_status"] == "MODEL_INFERENCE_NOT_VERIFIED":
            lines.append("Recommandation proposée par le modèle, non vérifiée : " + synthesis["recommendation"])
        else:
            lines.append("Recommandation non émise : aucun lien explicite avec les faits cités.")
        lines += ["Risque à examiner selon le modèle : " + _plain(x) for x in synthesis["risks"] if isinstance(x,str)]
    lines += ["Limite : " + _plain(x) for x in evidence["unknowns"]]
    return "\n".join(lines)


def _source_doc_record(project: str, src: dict) -> dict:
    suffix = f"@{src['commit'][:12]}#L{src['start_line']}-L{src['end_line']}"
    prefix = f"{project}:"
    budget = 120 - len(prefix) - len(suffix)
    path = src["path"]
    if len(path) > budget:
        keep = max(8, budget - 3)
        path = "..." + path[-keep:]
    name = f"{prefix}{path}{suffix}"
    return {
        "name": name,
        "text": src["text"],
        "sha256": _sha_text(src["text"]),
    }


def execute_turn(
    home: Path,
    row,
    *,
    generate_fn,
    check_active_fn,
    model_fallback_fn,
    lease,
) -> tuple[str, dict, list[dict], dict, list[dict]]:
    """Run a bounded read-only Git mission under a P0 Store lease.

    Returns (answer, identity, docs_records, usage_totals, messages_log).
    """
    home = Path(home)
    tid = row["tid"]
    parsed = parse_mission(row["question"])
    pid = parsed["project"]
    question = parsed["question"]

    mapping = load_projects_map(home)
    if pid not in mapping:
        raise MissionRefusal(f"Projet non enregistré : {pid}")

    if row["mission_project"] != pid or not row["mission_commit"] or parsed["commit_ref"] not in (None, row["mission_commit"]):
        raise MissionRefusal("Révision d’admission manquante ou incohérente.")

    # Hard mutation refusal before opening a model call.
    if is_mutation_request(question):
        answer = (
            f"Mission Git lecture seule · {pid} · Refus : MUTATION_OR_FORBIDDEN_ACTION.\n"
            "Ce service n’accorde aucun droit d’écriture, de push, de déploiement, de shell "
            "ou de réactivation Quant."
        )
        identity = {
            "model": None,
            "model_evidence": "deterministic_guard",
            "model_calls": 0,
            "p0_status": "BLOCK",
            "p0_task_id": None,
            "p0_receipt_sha256": None,
            "mission_project": pid,
            "mission_commit": row["mission_commit"],
            "verifier_verdict": "REFUSED_MUTATION_REQUEST",
            "verifier_issues": [{"code": "MUTATION_OR_FORBIDDEN_ACTION", "detail": "Requête d'écriture ou d'action refusée."}],
            "tool_trace": [],
            "verified_sources": [],
        }
        return answer, identity, [], {}, []

    reader = ReadOnlyGitProject(mapping[pid], pid, row["mission_commit"])
    fixture_name, _, manifest_sha, task_id = mission_binding(tid, pid, reader.commit, question)
    _, fixtures = store_paths(home)
    if task_id != row["p0_task_id"] or lease is None or lease["id"] != task_id:
        raise MissionRefusal("Bail étranger à la demande admise.")

    usage_totals: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    messages_log: list[dict] = []
    tool_trace: list[dict] = []
    sources: list[dict] = []
    seen_calls: set[str] = set()
    seen_blobs: set[str] = set()
    context_bytes = 0
    model_calls = 0
    last_identity = model_fallback_fn()

    def add_usage(usage: dict) -> None:
        if not isinstance(usage, dict):
            return
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            val = usage.get(key)
            if type(val) is int and val >= 0:
                usage_totals[key] += val

    @contextlib.contextmanager
    def _lease_quarantine_guard(store_obj: Store, leased_task_id: str):
        try:
            yield
        except BaseException:
            with contextlib.suppress(sqlite3.Error, Refusal):
                with store_obj.tx():
                    cur = store_obj.db.execute(
                        "SELECT generation FROM tasks WHERE id=? AND status='LEASED'",
                        (leased_task_id,),
                    ).fetchone()
                    if cur is not None:
                        next_gen = cur["generation"] + 1
                        store_obj.db.execute(
                            "UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, "
                            "generation=?, reason='EXPIRED_EFFECT_OUTCOME_UNKNOWN' WHERE id=? AND status='LEASED'",
                            (next_gen, leased_task_id),
                        )
                        store_obj.event(
                            "BLOCK",
                            leased_task_id,
                            reason="EXPIRED_EFFECT_OUTCOME_UNKNOWN",
                            generation=next_gen,
                        )
            raise

    with open_store(home) as store, contextlib.ExitStack() as _lease_stack:
        _lease_stack.enter_context(_lease_quarantine_guard(store, task_id))
        scope = store.scope_for_lease(lease, pid)

        def assert_live() -> None:
            check_active_fn()
            if not scope.is_running():
                raise MissionRefusal("Bail P0 arrêté ou expiré.")

        # Phase 1: Bounded agentic investigation loop.
        investigate_system = (
            "Tu es JARVIS en investigation Git STRICTEMENT LECTURE SEULE sur le commit "
            f"{reader.commit} du projet {pid}. Choisis exactement une action JSON par étape : "
            "tree, search, read, finalize ou abstain. Budget limité. "
            "ETAT.md est lisible par tranches. search est littérale et sa couverture peut être partielle. "
            "N'invente aucun contenu : utilise read pour authentifier les extraits avant finalize."
        )
        observations_summary: list[dict] = []
        abstain_reason = ""
        tool_calls_used = 0

        for step_idx in range(1, MAX_TOOL_STEPS + 1):
            assert_live()
            step_prompt = canonical(
                {
                    "question": question,
                    "step": step_idx,
                    "remaining_steps": MAX_TOOL_STEPS - step_idx + 1,
                    "remaining_tool_calls": MAX_TOOL_CALLS - tool_calls_used,
                    "observations": observations_summary,
                }
            )
            step_messages = [
                {"role": "system", "content": investigate_system},
                {"role": "user", "content": step_prompt},
            ]
            messages_log.extend(step_messages)
            raw_step, usage, *obs = generate_fn(step_messages, response_schema=STEP_SCHEMA)
            model_calls += 1
            add_usage(usage)
            if obs:
                last_identity = dict(obs[0])
            assert_live()
            step_data = json.loads(raw_step)
            action = step_data.get("action")
            if action == "finalize":
                tool_trace.append({"step": step_idx, "action": "finalize", "reason": step_data.get("reason", "")[:200]})
                break
            if action == "abstain":
                abstain_reason = str(step_data.get("reason", "")).strip()[:240]
                tool_trace.append({"step": step_idx, "action": "abstain", "reason": abstain_reason})
                break
            if tool_calls_used >= MAX_TOOL_CALLS:
                tool_trace.append({"step": step_idx, "action": action, "status": "budget_exhausted"})
                break
            call_key = canonical(
                {
                    "action": action,
                    "path": step_data.get("path", ""),
                    "prefix": step_data.get("prefix", ""),
                    "query": step_data.get("query", ""),
                    "start_line": step_data.get("start_line", 1),
                    "max_lines": step_data.get("max_lines", MAX_READ_LINES),
                }
            )
            if call_key in seen_calls:
                tool_trace.append({"step": step_idx, "action": action, "status": "deduplicated"})
                observations_summary.append({"step": step_idx, "action": action, "note": "already_executed"})
                continue
            seen_calls.add(call_key)
            tool_calls_used += 1
            try:
                if action == "tree":
                    res = reader.tree(step_data.get("prefix", ""))
                    observations_summary.append(
                        {
                            "step": step_idx,
                            "action": "tree",
                            "prefix": res["prefix"],
                            "paths": [e["path"] for e in res["entries"][:40]],
                            "total_admissible": res["total_admissible"],
                            "excluded": res["excluded"],
                        }
                    )
                    tool_trace.append(
                        {
                            "step": step_idx,
                            "action": "tree",
                            "prefix": res["prefix"],
                            "total_admissible": res["total_admissible"],
                            "excluded": res["excluded"],
                            "status": "ok",
                        }
                    )
                elif action == "search":
                    res = reader.search(step_data.get("query", ""), step_data.get("prefix", ""))
                    observations_summary.append(
                        {
                            "step": step_idx,
                            "action": "search",
                            "query": res["query"],
                            "hits": res["hits"][:10],
                            "coverage": res["coverage"],
                        }
                    )
                    tool_trace.append(
                        {
                            "step": step_idx,
                            "action": "search",
                            "query": res["query"],
                            "prefix": res["prefix"],
                            "hit_count": len(res["hits"]),
                            "coverage": res["coverage"],
                            "scanned_files": res["scanned_files"],
                            "status": "ok",
                        }
                    )
                elif action == "read":
                    path = step_data.get("path", "")
                    res = reader.read(
                        path,
                        int(step_data.get("start_line", 1)),
                        min(int(step_data.get("max_lines", MAX_READ_LINES)), MAX_READ_LINES),
                    )
                    text_len = len(res["text"].encode("utf-8"))
                    if res["blob_oid"] not in seen_blobs and len(seen_blobs) >= MAX_BLOBS:
                        raise MissionRefusal("Budget de blobs distincts dépassé.")
                    if context_bytes + text_len > MAX_CONTEXT_BYTES:
                        raise MissionRefusal("Budget de contexte UTF-8 dépassé.")
                    seen_blobs.add(res["blob_oid"])
                    context_bytes += text_len
                    sources.append(res)
                    source_num = len(sources)
                    observations_summary.append(
                        {
                            "step": step_idx,
                            "action": "read",
                            "source_number": source_num,
                            "path": res["path"],
                            "blob_oid": res["blob_oid"],
                            "start_line": res["start_line"],
                            "end_line": res["end_line"],
                            "text": res["text"],
                        }
                    )
                    tool_trace.append(
                        {
                            "step": step_idx,
                            "action": "read",
                            "source_number": source_num,
                            "path": res["path"],
                            "blob_oid": res["blob_oid"],
                            "blob_sha256": res["blob_sha256"],
                            "start_line": res["start_line"],
                            "end_line": res["end_line"],
                            "start_byte": res["start_byte"],
                            "end_byte": res["end_byte"],
                            "slice_sha256": res["slice_sha256"],
                            "status": "ok",
                        }
                    )
                else:
                    raise MissionRefusal("Action d'outil inconnue.")
            except MissionRefusal as exc:
                tool_trace.append(
                    {
                        "step": step_idx,
                        "action": action,
                        "status": "refused",
                        "reason": str(exc),
                    }
                )
                observations_summary.append(
                    {"step": step_idx, "action": action, "status": "refused", "reason": str(exc)}
                )

        assert_live()

        # Phase 2: Synthesis or honest abstention.
        if abstain_reason or not sources:
            synthesis = {
                "observed_facts": [],
                "unknowns": [abstain_reason or "Aucune source pertinente n'a été lue au commit épinglé."],
                "risks": [],
                "recommendation": "Fournir ou cibler une pièce canonique supplémentaire présente dans le dépôt.",
            }
            verification = verify_synthesis(synthesis, sources, question)
        else:
            synth_system = (
                "Tu es JARVIS, directeur technique senior. Synthétise uniquement à partir "
                "des sources authentifiées [1]..[N] ci-dessous. Chaque fait de observed_facts "
                "doit recopier une ligne ENTIÈRE exacte (pas de paraphrase), présente dans chacun des extraits cités. "
                "Numérote les références dans recommendation ([1], etc.) en reliant ton conseil aux lignes citées. "
                "Si elles se contredisent, signale le désaccord et abstiens-toi (observed_facts vide). "
                "Une source peut se tromper ; une recherche littérale même complète ne prouve pas une absence sémantique. "
                "Formule unknowns comme des questions sans réponse, pas des affirmations. "
                "Distingue contenu des pièces, unknowns (UNKNOWN), "
                "risks et recommendation (sans jamais violer 0 EUR, STOP ni la non-réactivation Quant)."
            )
            sources_payload = {
                str(i): {
                    "path": s["path"],
                    "commit": s["commit"],
                    "lines": f"{s['start_line']}-{s['end_line']}",
                    "text": s["text"],
                }
                for i, s in enumerate(sources, 1)
            }
            synth_messages = [
                {"role": "system", "content": synth_system},
                {
                    "role": "user",
                    "content": canonical({"question": question, "sources": sources_payload, "searches": [x["coverage"] for x in tool_trace if "coverage" in x]}),
                },
            ]
            messages_log.extend(synth_messages)
            raw_synth, usage, *obs = generate_fn(
                synth_messages, response_schema=SYNTHESIS_SCHEMA, max_tokens=800
            )
            model_calls += 1
            add_usage(usage)
            if obs:
                last_identity = dict(obs[0])
            assert_live()
            synthesis = json.loads(raw_synth)
            verification = verify_synthesis(synthesis, sources, question)

        assert_live()
        docs_records = [_source_doc_record(pid, s) for s in sources]
        evidence = _decision_evidence(synthesis, verification, tool_trace, question)
        answer = _render_answer(pid, reader.commit, synthesis, verification, sources, evidence)

        # Phase 3: Commit P0 Store terminal state.
        p0_status = "BLOCK"
        p0_receipt_sha256: str | None = None
        if verification["verdict"] in (MATCHED, "ABSTAIN_INSUFFICIENT_EVIDENCE"):
            actual = observe(fixtures, "sha256", fixture_name)
            term = store.finish(lease, actual)
            p0_status = term["status"]
            row_rcpt = store.db.execute(
                "SELECT evidence FROM receipts WHERE task_id=?", (task_id,)
            ).fetchone()
            if row_rcpt is not None:
                p0_receipt_sha256 = _sha_text(row_rcpt["evidence"])
        else:
            reason_code = verification["issues"][0]["code"] if verification["issues"] else "VERIFIER_REJECTED"
            with store.tx():
                active_row = store._active(lease, time.time())
                term = store._terminal(active_row, "BLOCK", reason_code)
                p0_status = term["status"]

    identity = {
        **last_identity,
        "model_calls": model_calls,
        "p0_task_id": task_id,
        "p0_status": p0_status,
        "p0_receipt_sha256": p0_receipt_sha256,
        "mission_project": pid,
        "mission_commit": reader.commit,
        "verifier_verdict": verification["verdict"],
        "decision_evidence": evidence,
        "verifier_issues": verification["issues"],
        "verifier_rules": verification["checked_rules"],
        "tool_trace": tool_trace,
        "verified_sources": [
            {
                "number": i,
                "path": s["path"],
                "commit": s["commit"],
                "blob_oid": s["blob_oid"],
                "blob_sha256": s["blob_sha256"],
                "start_line": s["start_line"],
                "end_line": s["end_line"],
                "start_byte": s["start_byte"],
                "end_byte": s["end_byte"],
                "slice_sha256": s["slice_sha256"],
            }
            for i, s in enumerate(sources, 1)
        ],
    }
    return answer, identity, docs_records, usage_totals, messages_log
