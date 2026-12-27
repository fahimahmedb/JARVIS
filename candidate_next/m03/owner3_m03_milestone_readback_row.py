import re

_REVISION = re.compile(r"[0-9a-f]{40}\Z")
_QUESTION = re.compile(r"/jalon (M0[1-6])(?:\s.*)?\Z", re.DOTALL)


def _valid_doc(doc):
    return (
        isinstance(doc, dict)
        and isinstance(doc.get("name"), str)
        and bool(doc["name"])
        and isinstance(doc.get("text"), str)
        and bool(doc["text"].strip())
    )


def parse_review(question, docs):
    """Project an authorized M03 readback row without source verification or I/O."""
    try:
        if not isinstance(question, str) or not isinstance(docs, list):
            return None
        if len(docs) != 2 or not all(_valid_doc(doc) for doc in docs):
            return None

        question_match = _QUESTION.fullmatch(question)
        if not question_match:
            return None
        role = question_match.group(1)

        evidence_doc = docs[1]
        name = evidence_doc["name"]
        path, separator, revision = name.rpartition("@")
        if separator != "@" or not _REVISION.fullmatch(revision):
            return None
        if not path.startswith("evidence/oracle/") or path == "evidence/oracle/":
            return None

        first_line = evidence_doc["text"].splitlines()[0]
        cells = first_line.split("|")
        if len(cells) != 5:
            return None
        if cells[0].strip() or cells[4].strip():
            return None
        if cells[1].strip() != role:
            return None

        observed = cells[2].strip()
        open_items = cells[3].strip()
        if not observed or not open_items:
            return None

        return {
            "observed": observed,
            "open": open_items,
            "revision": revision,
        }
    except Exception:
        return None
