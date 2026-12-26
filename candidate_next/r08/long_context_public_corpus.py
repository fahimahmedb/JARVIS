"""Deterministic public synthetic multi-document corpus (DEV candidate only).

Scope: LOCAL_FIXTURE_ONLY.  No model call, no retrieval call, no hidden label,
no oracle.  Every fact needed to answer a question is written verbatim inside
the generated text; the descriptors carry only what the text already states.

Source rights are declared per document (PUBLIC_SYNTHETIC / CC0_SYNTHETIC).
Documents whose rights are not public are never emitted into the corpus body.

Token counts are reported as UNKNOWN unless a pinned tokenizer is supplied.
No fake length is ever produced.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = [
    "CorpusError",
    "DuplicateSourceError",
    "MissingSourceError",
    "MissingRevisionError",
    "TokenCountUnknown",
    "RIGHTS_PUBLIC",
    "RIGHTS_ALL",
    "UNITS",
    "Document",
    "CorpusPlan",
    "build_corpus",
    "controlled_pair",
    "count_units",
    "sha256_hex",
    "late_third_case",
    "b188_proposal",
    "b109_grounding_ablation",
]

# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------


class CorpusError(ValueError):
    """Base class for every admission refusal raised by this module."""


class DuplicateSourceError(CorpusError):
    """Two descriptors share the same source id."""


class MissingSourceError(CorpusError):
    """A descriptor references a source id that was never provided."""


class MissingRevisionError(CorpusError):
    """A descriptor carries no revision, or a revision that is not declared."""


# --------------------------------------------------------------------------
# Rights
# --------------------------------------------------------------------------

RIGHTS_PUBLIC = ("PUBLIC_SYNTHETIC", "CC0_SYNTHETIC")
RIGHTS_ALL = RIGHTS_PUBLIC + ("INTERNAL_SYNTHETIC", "REDACTED_SYNTHETIC")

# --------------------------------------------------------------------------
# Units / token accounting
# --------------------------------------------------------------------------

UNITS = ("byte", "character", "word")
TokenCountUnknown = None  # stable sentinel: "actual pinned tokenizer unavailable"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def count_units(text: str) -> Dict[str, int]:
    """Stable byte/word/character counts.

    ``byte`` counts UTF-8 encoded bytes, ``character`` counts Unicode code
    points and ``word`` counts whitespace separated tokens.  All three are
    pure functions of the exact string, therefore reproducible everywhere.
    """
    if not isinstance(text, str):
        raise CorpusError("UNIT_COUNT_REQUIRES_TEXT")
    raw = text.encode("utf-8")
    return {
        "byte": len(raw),
        "character": len(text),
        "word": len(text.split()),
    }


def describe_units(text: str) -> Dict[str, object]:
    """Counts plus digest, plus an explicit UNKNOWN for tokens."""
    units = count_units(text)
    return {
        "counts": units,
        "sha256": sha256_hex(text.encode("utf-8")),
        "token_count": TokenCountUnknown,
        "token_count_status": "UNKNOWN_PINNED_TOKENIZER_UNAVAILABLE",
    }


def tokenize_count(text: str, tokenizer) -> int:
    """Count tokens with an explicitly supplied pinned tokenizer.

    The tokenizer must be provided by the caller and pinned by digest; this
    module never downloads, imports or constructs one.  Without it the answer
    stays UNKNOWN (see :data:`TokenCountUnknown`).
    """
    if tokenizer is None:
        return TokenCountUnknown  # type: ignore[return-value]
    encoded = tokenizer.encode(text)
    return len(encoded)


# --------------------------------------------------------------------------
# Descriptors
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Document:
    """One public synthetic source with its revision and current rights.

    ``placement`` is where the relevant fact of this document sits inside the
    corpus body: ``"edge"`` (first or last third) or ``"middle"`` (middle
    third).  ``relevant`` marks documents that carry an answerable fact.
    """

    source_id: str
    revision: str
    rights: str
    topic: str
    fact: str
    relevant: bool = True
    placement: str = "edge"
    body_template: str = (
        "SOURCE {source_id} REVISION {revision} RIGHTS {rights} TOPIC {topic}. "
        "SECTION body. {fact} "
        "SECTION close. Record kept under source {source_id} revision {revision}."
    )

    def text(self) -> str:
        return self.body_template.format(
            source_id=self.source_id,
            revision=self.revision,
            rights=self.rights,
            topic=self.topic,
            fact=self.fact,
        )


@dataclass(frozen=True)
class CorpusPlan:
    """Ordered manifest of the corpus: descriptors, order and rights."""

    order: Tuple[str, ...]
    documents: Tuple[Document, ...]
    pair_id: str = "controlled"
    corpus_id: str = "public-synthetic-v1"

    def manifest(self) -> Dict[str, object]:
        entries = []
        for index, source_id in enumerate(self.order):
            doc = self.document(source_id)
            entries.append(
                {
                    "index": index,
                    "source_id": doc.source_id,
                    "revision": doc.revision,
                    "rights": doc.rights,
                    "topic": doc.topic,
                    "relevant": doc.relevant,
                    "placement": doc.placement,
                }
            )
        return {
            "corpus_id": self.corpus_id,
            "pair_id": self.pair_id,
            "order": list(self.order),
            "documents": entries,
            "rights": [self.document(s).rights for s in self.order],
        }

    def document(self, source_id: str) -> Document:
        for doc in self.documents:
            if doc.source_id == source_id:
                return doc
        raise MissingSourceError(f"MISSING_SOURCE:{source_id}")

    def rights_current(self) -> Dict[str, str]:
        return {doc.source_id: doc.rights for doc in self.documents}


# --------------------------------------------------------------------------
# Admission checks
# --------------------------------------------------------------------------


def _admit(documents: Sequence[Document], order: Optional[Sequence[str]]) -> CorpusPlan:
    seen: Dict[str, Document] = {}
    for doc in documents:
        if not doc.source_id:
            raise MissingSourceError("MISSING_SOURCE_ID")
        if not doc.revision:
            raise MissingRevisionError(f"MISSING_REVISION:{doc.source_id}")
        if doc.source_id in seen:
            raise DuplicateSourceError(f"DUPLICATE_SOURCE:{doc.source_id}")
        if doc.rights not in RIGHTS_ALL:
            raise CorpusError(f"UNKNOWN_RIGHTS:{doc.rights}")
        seen[doc.source_id] = doc

    if order is None:
        order_ids = tuple(seen)
    else:
        order_ids = tuple(order)
        if len(order_ids) != len(set(order_ids)):
            raise DuplicateSourceError("DUPLICATE_SOURCE_IN_ORDER")
        for source_id in order_ids:
            if source_id not in seen:
                raise MissingSourceError(f"MISSING_SOURCE:{source_id}")
        for source_id in seen:
            if source_id not in order_ids:
                raise MissingSourceError(f"MISSING_SOURCE_IN_ORDER:{source_id}")

    return CorpusPlan(order=order_ids, documents=tuple(seen.values()))


# --------------------------------------------------------------------------
# Corpus construction
# --------------------------------------------------------------------------


def build_corpus(
    documents: Sequence[Document],
    order: Optional[Sequence[str]] = None,
    *,
    distractor_repeat: int = 2,
    corpus_id: str = "public-synthetic-v1",
    pair_id: str = "controlled",
) -> Dict[str, object]:
    """Render a deterministic public synthetic corpus.

    * descriptors are admitted exactly once (duplicate source refused),
    * a missing source or revision is refused before any rendering,
    * only documents with current public rights are emitted in the body,
    * relevant facts are placed at the edges or in the middle of the body,
    * repeated topic distractors are interleaved between real documents,
    * counts and digests are stable for the same input.
    """
    if distractor_repeat < 0:
        raise CorpusError("NEGATIVE_DISTRACTOR_REPEAT")

    plan = _admit(documents, order)
    manifest = plan.manifest()
    manifest["corpus_id"] = corpus_id

    emitted: List[str] = []
    blocks: List[str] = []
    distractor_topics: List[str] = []
    hidden: List[str] = []

    for index, source_id in enumerate(plan.order):
        doc = plan.document(source_id)
        if doc.rights not in RIGHTS_PUBLIC:
            hidden.append(source_id)
            continue
        block = doc.text()
        blocks.append(block)
        emitted.append(source_id)
        if distractor_repeat and index < len(plan.order) - 1:
            for _ in range(distractor_repeat):
                noise = _distractor(doc.topic, index)
                distractor_topics.append(doc.topic)
                blocks.append(noise)

    body = "\n\n".join(blocks) + "\n"
    unit = describe_units(body)

    # Placement is measured on the emitted body, thirds by block offsets.
    placements = _measure_placements(body, [plan.document(s) for s in emitted])

    return {
        "manifest": manifest,
        "body": body,
        "units": unit["counts"],
        "body_sha256": unit["sha256"],
        "token_count": unit["token_count"],
        "token_count_status": unit["token_count_status"],
        "emitted_sources": emitted,
        "hidden_sources": hidden,
        "distractor_topics": distractor_topics,
        "placements": placements,
        "labels": {},  # no hidden label / no oracle: answers live in the text
    }


def _distractor(topic: str, index: int) -> str:
    """Repeated topic distractor: same topic vocabulary, no answerable fact."""
    return (
        f"NOTE n{index} TOPIC {topic}. This note repeats the topic wording of "
        f"the surrounding records and carries no figure, no date and no "
        f"decision. Reading it again does not add information. "
        f"(repeated distractor for topic {topic})"
    )


def _measure_placements(body: str, docs: Sequence[Document]) -> Dict[str, Dict[str, object]]:
    total = len(body)
    thirds = {"edge_start": (0, total // 3), "middle": (total // 3, 2 * total // 3),
              "edge_end": (2 * total // 3, total)}
    out: Dict[str, Dict[str, object]] = {}
    for doc in docs:
        fact = doc.fact
        pos = body.find(fact)
        if pos < 0:
            out[doc.source_id] = {"fact_offset": None, "third": "MISSING_FACT"}
            continue
        mid = pos + len(fact) // 2
        where = "UNKNOWN"
        for name, (lo, hi) in thirds.items():
            if lo <= mid < hi:
                where = name
                break
        out[doc.source_id] = {"fact_offset": pos, "third": where}
    return out


# --------------------------------------------------------------------------
# Controlled pair (same corpus, same manifest / order / rights)
# --------------------------------------------------------------------------


def controlled_pair(
    documents: Sequence[Document],
    order: Optional[Sequence[str]] = None,
    *,
    distractor_repeat: int = 2,
    corpus_id: str = "public-synthetic-v1",
    pair_id: str = "controlled",
) -> Dict[str, object]:
    """Two corpora from the SAME corpus manifest, order and rights.

    Both sides therefore share ``manifest_sha256``, ``order`` and ``rights``;
    only the rendering knob (distractor repetition) differs.  This is the
    controlled pair required to isolate layout effects from content effects.
    """
    base = build_corpus(
        documents, order,
        distractor_repeat=distractor_repeat,
        corpus_id=corpus_id, pair_id=pair_id,
    )
    variant = build_corpus(
        documents, order,
        distractor_repeat=distractor_repeat + 1,
        corpus_id=corpus_id, pair_id=pair_id,
    )
    manifest_sha = sha256_hex(
        json.dumps(base["manifest"], sort_keys=True, ensure_ascii=True).encode("utf-8")
    )
    base["manifest_sha256"] = manifest_sha
    variant["manifest_sha256"] = manifest_sha
    return {
        "pair_id": pair_id,
        "shared": {
            "manifest_sha256": manifest_sha,
            "order": list(base["manifest"]["order"]),
            "rights": base["manifest"]["rights"],
        },
        "left": base,
        "right": variant,
    }


# --------------------------------------------------------------------------
# E16 / B188 / B109
# --------------------------------------------------------------------------


def _default_documents() -> List[Document]:
    return [
        Document("src-alpha", "r1", "PUBLIC_SYNTHETIC", "harbour",
                 "The harbour ledger records 42 crates on 2026-03-04.",
                 relevant=True, placement="edge"),
        Document("src-beta", "r2", "CC0_SYNTHETIC", "harbour",
                 "Topic repetition note about the harbour with no figure at all.",
                 relevant=False, placement="middle"),
        Document("src-gamma", "r3", "PUBLIC_SYNTHETIC", "foundry",
                 "The foundry shipped 17 castings on 2026-03-09.",
                 relevant=True, placement="middle"),
        Document("src-delta", "r1", "PUBLIC_SYNTHETIC", "harbour",
                 "The harbour ledger records 58 crates on 2026-04-01.",
                 relevant=True, placement="edge"),
    ]


def late_third_case(
    documents: Optional[Sequence[Document]] = None,
    order: Optional[Sequence[str]] = None,
    *,
    distractor_repeat: int = 2,
) -> Dict[str, object]:
    """E16: exactly ONE relevant fact placed in the late (last) third.

    The remaining relevant facts are forced to the early third so that the
    late third holds one and only one answerable fact.
    """
    docs = list(documents) if documents is not None else _default_documents()
    relevant = [d for d in docs if d.relevant]
    if not relevant:
        raise CorpusError("E16_REQUIRES_ONE_RELEVANT_FACT")

    adjusted: List[Document] = []
    late_target = relevant[-1].source_id
    for doc in docs:
        if not doc.relevant:
            adjusted.append(doc)
        elif doc.source_id == late_target:
            adjusted.append(_with(doc, placement="edge_late"))
        else:
            adjusted.append(_with(doc, placement="edge_early"))

    if order is None:
        early = [d.source_id for d in adjusted
                 if d.relevant and d.source_id != late_target]
        distract = [d.source_id for d in adjusted if not d.relevant]
        order = early + distract + [late_target]

    corpus = build_corpus(adjusted, order, distractor_repeat=distractor_repeat)
    late_third_ids = [
        source_id for source_id, info in corpus["placements"].items()
        if info["third"] == "edge_end"
    ]
    relevant_ids = [d.source_id for d in adjusted if d.relevant]
    late_relevant = [s for s in late_third_ids if s in relevant_ids]

    return {
        "case": "E16",
        "late_third_relevant": late_relevant,
        "late_third_count": len(late_relevant),
        "assert_exactly_one": len(late_relevant) == 1,
        "corpus": corpus,
    }


def _with(doc: Document, **changes) -> Document:
    data = {
        "source_id": doc.source_id,
        "revision": doc.revision,
        "rights": doc.rights,
        "topic": doc.topic,
        "fact": doc.fact,
        "relevant": doc.relevant,
        "placement": doc.placement,
        "body_template": doc.body_template,
    }
    data.update(changes)
    return Document(**data)


def b188_proposal(
    documents: Optional[Sequence[Document]] = None,
    order: Optional[Sequence[str]] = None,
    *,
    distractor_repeat: int = 2,
    revision_of: Optional[Dict[str, str]] = None,
) -> Dict[str, object]:
    """B188: a proposal over the corpus, expressed as ordered source facts.

    The proposal is a *structured claim* (source -> revision -> fact digest),
    it is not a model output and it is not executed.  ``revision_of`` allows a
    caller to propose a different revision per source; a proposal referencing
    an unknown source or an undeclared revision is refused.
    """
    docs = list(documents) if documents is not None else _default_documents()
    corpus = build_corpus(docs, order, distractor_repeat=distractor_repeat)
    plan = _admit(docs, order)
    revision_of = dict(revision_of or {})

    entries = []
    for source_id in plan.order:
        doc = plan.document(source_id)
        proposed_revision = revision_of.get(source_id, doc.revision)
        if source_id not in {d.source_id for d in docs}:
            raise MissingSourceError(f"B188_MISSING_SOURCE:{source_id}")
        if not proposed_revision:
            raise MissingRevisionError(f"B188_MISSING_REVISION:{source_id}")
        entries.append({
            "source_id": source_id,
            "revision": proposed_revision,
            "revision_matches_descriptor": proposed_revision == doc.revision,
            "fact_sha256": sha256_hex(doc.fact.encode("utf-8")),
            "text_sha256": sha256_hex(doc.text().encode("utf-8")),
        })

    proposal = {
        "kind": "B188_PROPOSAL",
        "executed": False,
        "model_call": False,
        "entries": entries,
    }
    proposal["proposal_sha256"] = sha256_hex(
        json.dumps(proposal, sort_keys=True, ensure_ascii=True).encode("utf-8")
    )
    return {"case": "B188", "proposal": proposal, "corpus": corpus}


def b109_grounding_ablation(
    documents: Optional[Sequence[Document]] = None,
    order: Optional[Sequence[str]] = None,
    *,
    distractor_repeat: int = 2,
) -> Dict[str, object]:
    """B109: grounding ablation — remove the answerable sentences.

    The ablated body keeps the same manifest, order and rights but drops every
    relevant fact, so any claim grounded on the ablated corpus must degrade.
    The ablated body is a derived fixture only; nothing is executed against a
    model or a retriever here.
    """
    docs = list(documents) if documents is not None else _default_documents()
    plan = _admit(docs, order)
    full = build_corpus(docs, order, distractor_repeat=distractor_repeat)

    ablated_docs = []
    for doc in plan.documents:
        if doc.relevant:
            ablated_docs.append(_with(
                doc,
                fact="[ABLATED] the answerable sentence was removed for grounding ablation.",
            ))
        else:
            ablated_docs.append(doc)

    ablated = build_corpus(ablated_docs, plan.order, distractor_repeat=distractor_repeat)

    removed = [d.source_id for d in plan.documents if d.relevant]
    kept = [d.source_id for d in plan.documents if not d.relevant]
    return {
        "case": "B109",
        "full": full,
        "ablated": ablated,
        "removed_facts": removed,
        "kept_distractors": kept,
        "ablated_has_fact": any(
            d.fact in ablated["body"] for d in plan.documents if d.relevant
        ),
        "full_has_fact": any(
            d.fact in full["body"] for d in plan.documents if d.relevant
        ),
    }
