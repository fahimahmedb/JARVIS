"""Reference/status view built from _consultation_page synthetic inputs (M05, lot G).

Scope: DEV_CANDIDATE_ONLY. Isolated, offline, no server, no private content.
The view reuses the versioned contract of jarvis.dashboard._consultation_page
(selection / review / item / document) plus the M06 receipt schema
(jarvis.m06_review.receipt["paths"] entries).

Guarantees exercised by the tests:
- Literal markup in synthetic text stays literal: it is escaped and, for
  control/directional characters, replaced by [U+XXXX] before escaping, so a
  "<script>" in a query, path or excerpt can never become a tag.
- Text and identity of the pieces are preserved: task id, commit, blob oid,
  source SHA-256, request/fence/review digests and citation digests are
  carried as labelled references; snippets are quoted as text, not content.
- No private content: only fields present in the documented synthetic schema
  are read; no filesystem, network, receipt store or document store access.
- An absent receipt or absent referential yields an explicit, non-attesting
  status: "NON_ATTESTED". Nothing in this view is a "consultation attestée".
"""
from __future__ import annotations

import html
import unicodedata

# Reference labels in the order used by _consultation_page's <dl>.
REFERENCE_ORDER = (
    "task_id",
    "commit",
    "blob",
    "source_sha256",
    "request_digest",
    "profiled_fence_sha256",
    "review_sha256",
    "raw_wire_sha256",
    "citation_sha256",
)

REVIEW_NOTES = {
    "BOUND_TEXT_ONLY": "Une citation est reliée au texte de cette source. Ce contrôle ne valide pas la conclusion.",
    "NO_LITERAL_MATCH": "Aucune ligne trouvée pour les expressions demandées. Aucune citation.",
    "NOT_REQUESTED": "Aucune citation demandée pour cette source.",
}

# Statuses of the candidate view.
STATUS_ATTESTED_INPUT = "INPUT_PRESENT_NOT_ATTESTED"          # pieces present, no receipt
STATUS_RECEIPT_OK = "RECEIPT_MATCHED_NOT_QUALIFIED"           # receipt matches, still not a consultation attestée
STATUS_RECEIPT_MISSING = "NON_ATTESTED_RECEIPT_ABSENT"        # receipt absent
STATUS_REFERENTIAL_MISSING = "NON_ATTESTED_REFERENTIAL_ABSENT"  # referential (item/review) absent
STATUS_INCONSISTENT = "NON_ATTESTED_INCONSISTENT"            # receipt contradicts the inputs

_UNSAFE_CATEGORIES = {"Cc", "Cf", "Zl", "Zp"}


class CandidateRefusal(ValueError):
    """Stable refusal: never export upstream diagnostics or private paths."""


def _need(ok, code):
    if not ok:
        raise CandidateRefusal(code)


def esc(value):
    """Literal-text escaping exactly as _consultation_page.

    Control and directional characters become [U+XXXX] so invisible markup
    cannot change reading order; the result is then HTML-escaped.
    """
    literal = "".join(
        f"[U+{ord(ch):04X}]" if unicodedata.category(ch) in _UNSAFE_CATEGORIES else ch
        for ch in str(value)
    )
    return html.escape(literal, quote=True)


def _is_sha(value):
    return type(value) is str and len(value) == 64 and all(
        c in "0123456789abcdef" for c in value
    )


def _is_oid40(value):
    return type(value) is str and len(value) == 40 and all(
        c in "0123456789abcdef" for c in value
    )


def _validate_inputs(selection, review, item, document):
    """Check the documented synthetic schema; refuse anything else."""
    _need(type(selection) is dict and selection.keys() == {
        "project", "task_id", "commit", "path", "profiled_fence_sha256"},
        "SELECTION_SCHEMA")
    _need(type(selection["project"]) is str and selection["project"] != "",
          "SELECTION_SCHEMA")
    _need(_is_sha(selection["task_id"]) and _is_oid40(selection["commit"]),
          "SELECTION_SCHEMA")
    _need(type(selection["path"]) is str and selection["path"] != "",
          "SELECTION_SCHEMA")
    _need(_is_sha(selection["profiled_fence_sha256"]), "SELECTION_SCHEMA")
    _need(type(review) is dict, "REVIEW_SCHEMA")
    for key in ("objective_version", "request_digest", "profiled_fence_sha256",
                "review_sha256", "paths"):
        _need(key in review, "REVIEW_SCHEMA")
    _need(_is_sha(review["request_digest"]) and _is_sha(review["review_sha256"])
          and _is_sha(review["profiled_fence_sha256"]), "REVIEW_SCHEMA")
    _need(type(review["paths"]) is list, "REVIEW_SCHEMA")
    _need(type(item) is dict and item.keys() >= {
        "path", "blob", "source_sha256", "review_status",
        "raw_wire_sha256", "citation_sha256"}, "ITEM_SCHEMA")
    _need(item["path"] == selection["path"], "ITEM_PATH_MISMATCH")
    _need(_is_oid40(item["blob"]) and _is_sha(item["source_sha256"]),
          "ITEM_SCHEMA")
    _need(item["review_status"] in REVIEW_NOTES, "ITEM_STATUS")
    if document is None:
        # Versioned contract: no projection means no requested search.
        _need(item["review_status"] == "NOT_REQUESTED"
              and item["citation_sha256"] is None
              and item["raw_wire_sha256"] is None, "DOCUMENT_ABSENT")
        return
    _need(type(document) is dict and document.get("path") == selection["path"],
          "DOCUMENT_SCHEMA")
    _need(type(document.get("searches")) is list, "DOCUMENT_SCHEMA")
    for search in document["searches"]:
        _need(type(search) is dict and type(search.get("query")) is str
              and type(search.get("matching_lines")) is int
              and search["matching_lines"] >= 0, "DOCUMENT_SCHEMA")
        _need(type(search.get("matches")) is list, "DOCUMENT_SCHEMA")
        for hit in search["matches"]:
            _need(type(hit) is dict and type(hit.get("excerpt")) is str
                  and type(hit.get("line")) is int and hit["line"] > 0
                  and type(hit.get("column")) is int and hit["column"] >= 0,
                  "DOCUMENT_SCHEMA")


def _reference_pairs(selection, review, item, document):
    """Ordered (label, value) pairs; only present pieces are referenced."""
    pairs = [
        ("Tâche", selection["task_id"]),
        ("Version de la source", selection["commit"]),
        ("Blob", item["blob"]),
        ("Source SHA-256", item["source_sha256"]),
        ("Demande SHA-256", review["request_digest"]),
        ("Liaison de la tentative", review["profiled_fence_sha256"]),
        ("Avis M06 SHA-256", review["review_sha256"]),
    ]
    if document is not None:
        pairs.append(("Flux reçu SHA-256", item["raw_wire_sha256"]))
    if item["citation_sha256"] is not None:
        pairs.append(("Citation SHA-256", item["citation_sha256"]))
    return pairs


def _receipt_check(receipt, selection, item, review, document):
    """Compare a supplied M06 receipt with the synthetic inputs, or abstain.

    Returns (status, detail). receipt is None when absent; the view then
    reports a non-attesting status instead of inventing an attestation.
    """
    if receipt is None:
        return STATUS_RECEIPT_MISSING, "Aucun reçu fourni : aucune consultation attestée."
    _need(type(receipt) is dict, "RECEIPT_SCHEMA")
    paths = receipt.get("paths")
    _need(type(paths) is list, "RECEIPT_SCHEMA")
    entry = None
    for row in paths:
        if type(row) is dict and row.get("path") == selection["path"]:
            _need(entry is None, "RECEIPT_DUPLICATE_PATH")
            entry = row
    if entry is None:
        return STATUS_REFERENTIAL_MISSING, "La pièce absente du reçu : aucune consultation attestée."
    if (entry.get("blob") != item["blob"]
            or entry.get("source_sha256") != item["source_sha256"]
            or entry.get("review_status") != item["review_status"]
            or entry.get("citation_sha256") != item["citation_sha256"]):
        return STATUS_INCONSISTENT, "Le reçu contredit les entrées synthétiques."
    if document is not None and entry.get("raw_wire_sha256") is not None:
        if entry["raw_wire_sha256"] != item["raw_wire_sha256"]:
            return STATUS_INCONSISTENT, "Le reçu contredit le flux reçu."
    if receipt.get("review_sha256") is not None and receipt.get("review_sha256") != review["review_sha256"]:
        return STATUS_INCONSISTENT, "Le reçu contredit l'avis de relecture."
    if receipt.get("profiled_fence_sha256") is not None and \
            receipt["profiled_fence_sha256"] != selection["profiled_fence_sha256"]:
        return STATUS_INCONSISTENT, "Le reçu contredit la liaison de tentative."
    return STATUS_RECEIPT_OK, "Reçu concordant : lecture attestée, conclusion toujours inconnue."


def build_view(selection, review, item, document, receipt=None):
    """Build the limited reference/status view from synthetic inputs only.

    Pure function: no I/O. Raises CandidateRefusal on schema violations.
    """
    _validate_inputs(selection, review, item, document)
    status, status_detail = _receipt_check(receipt, selection, item, review, document)
    pairs = _reference_pairs(selection, review, item, document)
    references = [{"label": label, "value": value, "text": esc(value)}
                   for label, value in pairs]
    searches = []
    if document is not None:
        for search in document["searches"]:
            searches.append({
                "query": search["query"],
                "query_text": esc(search["query"]),
                "matching_lines": search["matching_lines"],
                "matches": [
                    {"line": hit["line"], "column": hit["column"],
                     "excerpt_text": esc(hit["excerpt"]),
                     "excerpt_truncated": bool(hit.get("excerpt_truncated"))}
                    for hit in search["matches"]
                ],
            })
    return {
        "view": "CONSULTATION_REFERENCE_VIEW/1",
        "status": status,
        "status_text": status_detail,
        "attested_consultation": False,
        "review_status": item["review_status"],
        "review_note": REVIEW_NOTES[item["review_status"]],
        "project_text": esc(selection["project"]),
        "path_text": esc(selection["path"]),
        "references": references,
        "searches": searches,
        "cited": item["citation_sha256"] is not None,
    }


def render_view(view):
    """Render the candidate view as a standalone offline HTML fragment.

    No server, no refresh link, no JSON endpoint: a frozen synthetic capture.
    """
    _need(type(view) is dict and view.get("view") == "CONSULTATION_REFERENCE_VIEW/1",
          "VIEW_SCHEMA")
    parts = ['''<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Références de consultation (DEV)</title>
<style>body{font:15px system-ui,sans-serif;background:#f2f5f8;color:#14243c;margin:0;padding:16px}
main{max-width:640px;margin:auto}section,article{background:#fff;border:1px solid #ccd8df;border-radius:12px;padding:14px;margin:12px 0}
h1{font-size:24px}h2{font-size:18px;margin:0 0 6px}h3{font-size:16px}
dt{font-weight:600;margin-top:10px}dd{margin:0}code{font:13px monospace;word-break:break-all}
code span{display:inline-block}blockquote{margin:8px 0 4px;white-space:pre-wrap;border-left:3px solid #0a5b63;padding-left:10px}
.status{color:#0a5b63;font-size:13px}.hint{border-left:3px solid #a75618;padding-left:10px}
small{color:#41526b}</style></head><body><main>''']
    parts.append('<header><small>JARVIS / ESSAI SYNTHÉTIQUE HORS LIGNE</small>'
                 '<h1>Références de consultation</h1>'
                 f'<p class="status">{esc(view["status"])}</p>'
                 f'<p class="hint">{esc(view["status_text"])}</p></header>')
    parts.append(f'<section><h2><code>{view["path_text"]}</code></h2>'
                 f'<p>Projet : {view["project_text"]}</p>'
                 f'<p class="status">{esc(view["review_note"])}</p>')
    for search in view["searches"]:
        n = search["matching_lines"]
        label = "ligne correspondante" if n in (0, 1) else "lignes correspondantes"
        parts.append(f'<article><h3><code>{search["query_text"]}</code></h3>'
                     f'<p class="status">{n} {label}</p>')
        for hit in search["matches"]:
            note = ' · extrait tronqué' if hit["excerpt_truncated"] else ''
            parts.append(f'<blockquote>{hit["excerpt_text"]}</blockquote>'
                         f'<small>Ligne {hit["line"]}, colonne {hit["column"]}{note}</small>')
        parts.append('</article>')
    parts.append('</section>')
    parts.append('<section><h2>Références</h2><dl>')
    for ref in view["references"]:
        chunks = "".join(f"<span>{ref['text'][i:i+16]}</span>"
                         for i in range(0, len(ref["text"]), 16))
        parts.append(f'<dt>{esc(ref["label"])}</dt><dd><code>{chunks}</code></dd>')
    parts.append('</dl></section>')
    parts.append('<footer><small>Capture synthétique figée. Aucun accès au projet '
                 'réel, aucune commande, aucune consultation attestée.</small></footer>')
    parts.append('</main></body></html>')
    return "".join(parts)


def example_inputs():
    """One synthetic (selection, review, item, document) tuple for self-check."""
    selection = {
        "project": "pilote-demo",
        "task_id": "a" * 64,
        "commit": "b" * 40,
        "path": "docs/demo.md",
        "profiled_fence_sha256": "f" * 64,
    }
    review = {
        "objective_version": 1,
        "request_digest": "c" * 64,
        "profiled_fence_sha256": "f" * 64,
        "review_sha256": "e" * 64,
        "paths": [],
    }
    item = {
        "path": "docs/demo.md",
        "blob": "1" * 40,
        "source_sha256": "2" * 64,
        "review_status": "BOUND_TEXT_ONLY",
        "raw_wire_sha256": "3" * 64,
        "wire_sha256": "4" * 64,
        "citation_sha256": "5" * 64,
    }
    document = {
        "path": "docs/demo.md",
        "searches": [
            {"query": "<script>alert(1)</script>",
             "matching_lines": 1, "shown": 1, "omitted": 0, "selection": "first",
             "matches": [{"line": 3, "column": 5, "excerpt_start_column": 5,
                          "excerpt": "line <script>text", "excerpt_truncated": False,
                          "start_byte": 10, "end_byte": 30, "pages": [0]}]},
        ],
    }
    return selection, review, item, document


def main(argv=None):
    """Offline self-check: render one fixture and print lengths, no server."""
    import json
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv not in ([], ["--self-check"]):
        print(json.dumps({"status": "BLOCK", "reason": "UNSUPPORTED_ARGS"}))
        return 2
    selection, review, item, document = example_inputs()
    view = build_view(selection, review, item, document)
    page = render_view(view)
    print(json.dumps({
        "status": "DEV_CANDIDATE_ONLY",
        "view_status": view["status"],
        "references": len(view["references"]),
        "page_bytes": len(page.encode("utf-8")),
        "attested_consultation": view["attested_consultation"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
