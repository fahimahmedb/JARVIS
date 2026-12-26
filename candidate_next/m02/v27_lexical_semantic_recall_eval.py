"""Hard project-scoped lexical recall vs optional semantic ranking adapters.

Synthetic, purely local support for PRODUCT:F16 (lexical memory, recall,
forget/erasure) and PRODUCT:F17 (optional semantic recall: measured gain
versus FTS, project isolation, deletion).  Stdlib only: no network, no
external service, no production mutation, no secrets, no wall clock.

This module is a fail-closed recall comparator, not a product qualification
and not a semantic model.  Its invariants:

* Retrieval is hard project-scoped.  Document keys are ``(project_id,
  doc_id)`` and one project id per query; every released hit is audited and
  any cross-project hit raises instead of being silently filtered.
* Forget/erasure writes a hash-chained tombstone, drops the record from every
  future query and closes the index for that key forever: an erased key can
  never be re-added, and an adapter or forged result that resurrects it is
  rejected.
* Semantic adapters are optional.  They may only re-score the lexical
  candidates of the requested project, one score per candidate.  They cannot
  introduce documents; any extra, missing, duplicated, foreign or erased key
  is a hard rejection.
* A semantic superiority claim requires the held-out split and a delta that
  strictly exceeds the configured noise margin.  Dev-split gains, ties at the
  margin and lexical-only runs are reported as NO_CLAIM.

All inputs are bounded and every ranking is deterministic, so benchmarks are
reproducible byte for byte.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
import random
import re

GENESIS_DIGEST = "0" * 64
TOMBSTONE_DOMAIN = "v27-tombstone-v1"

MAX_PROJECT_ID = 64
MAX_DOC_ID = 64
MAX_REASON = 160
MAX_QUERY_TEXT = 512
MAX_DOCUMENT_TEXT = 4000
MAX_K = 32
DEFAULT_K = 5

MAX_PROJECTS = 16
MIN_DOCS_PER_PROJECT = 2
MAX_DOCS_PER_PROJECT = 64

DEV = "dev"
HELD_OUT = "held-out"
SPLITS = (DEV, HELD_OUT)

LEXICAL = "lexical"
K1 = 1.2

NO_SUPERIORITY_CLAIM = (
    "NO_CLAIM: semantic superiority is not established; a claim needs a "
    "held-out delta strictly above the configured noise margin"
)

COMMON_FILLERS = tuple(f"common{i:02d}" for i in range(8))

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class RecallError(Exception):
    """Base class for every fail-closed rejection of this module."""


class InvalidInputError(RecallError):
    """A bounded input is missing, malformed or out of bounds."""


class CrossProjectLeakageError(RecallError):
    """A hit or adapter score escapes the requested project scope."""


class ErasedRecordError(RecallError):
    """An erased key would be re-added or return through a recall query."""


class AdapterContractError(RecallError):
    """A semantic adapter violated the one-score-per-candidate contract."""


class ErasureVerificationError(RecallError):
    """A tombstone chain or the live index failed erasure verification."""


class UnknownDocumentError(RecallError):
    """Forget requested for a key that is not live in the index."""


class DuplicateDocumentError(RecallError):
    """Add requested for a key that is already live in the index."""


def _check_token(value, name, limit):
    if (
        type(value) is not str
        or not value
        or len(value) > limit
        or value != value.strip()
        or any(character.isspace() for character in value)
    ):
        raise InvalidInputError(f"INVALID_{name}")


def _check_reason(value, name="REASON", limit=MAX_REASON):
    # Erasure reasons are human sentences: internal spaces are allowed, but
    # blank, padded or oversized text is still rejected.
    if (
        type(value) is not str
        or not value.strip()
        or len(value) > limit
        or value != value.strip()
    ):
        raise InvalidInputError(f"INVALID_{name}")


def tokenize(text):
    """Lower-cased ASCII alphanumeric terms of a bounded text."""
    if type(text) is not str or not text or len(text) > MAX_DOCUMENT_TEXT:
        raise InvalidInputError("INVALID_TEXT")
    return tuple(_TOKEN_RE.findall(text.lower()))


def compute_tombstone_digest(project_id, doc_id, reason, sequence, prev_digest):
    """Recomputable digest of one erasure record (its verifiable identity)."""
    _check_token(project_id, "PROJECT_ID", MAX_PROJECT_ID)
    _check_token(doc_id, "DOC_ID", MAX_DOC_ID)
    _check_reason(reason, "REASON", MAX_REASON)
    if type(sequence) is not int or sequence < 0:
        raise InvalidInputError("INVALID_SEQUENCE")
    if type(prev_digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", prev_digest):
        raise InvalidInputError("INVALID_PREV_DIGEST")
    payload = {
        "domain": TOMBSTONE_DOMAIN,
        "project_id": project_id,
        "doc_id": doc_id,
        "reason": reason,
        "sequence": sequence,
        "prev_digest": prev_digest,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Tombstone:
    """Hash-chained erasure record; receipts keep the data, not the content."""

    project_id: str
    doc_id: str
    reason: str
    sequence: int
    prev_digest: str
    digest: str


def make_tombstone(project_id, doc_id, reason, sequence, prev_digest):
    return Tombstone(
        project_id=project_id,
        doc_id=doc_id,
        reason=reason,
        sequence=sequence,
        prev_digest=prev_digest,
        digest=compute_tombstone_digest(
            project_id, doc_id, reason, sequence, prev_digest
        ),
    )


def verify_tombstone_chain(tombstones):
    """Verify order, links and digests of a tombstone ledger; head digest out.

    Anchoring the returned head digest in an external receipt is the caller's
    job; this function proves internal consistency and tamper evidence.
    """
    seen = set()
    prev = GENESIS_DIGEST
    for expected_sequence, tombstone in enumerate(tombstones):
        if not isinstance(tombstone, Tombstone):
            raise ErasureVerificationError("INVALID_TOMBSTONE_RECORD")
        key = (tombstone.project_id, tombstone.doc_id)
        if key in seen:
            raise ErasureVerificationError("DUPLICATE_TOMBSTONE")
        if tombstone.sequence != expected_sequence:
            raise ErasureVerificationError("BROKEN_SEQUENCE")
        if tombstone.prev_digest != prev:
            raise ErasureVerificationError("BROKEN_LINK")
        if tombstone.digest != compute_tombstone_digest(
            tombstone.project_id,
            tombstone.doc_id,
            tombstone.reason,
            tombstone.sequence,
            tombstone.prev_digest,
        ):
            raise ErasureVerificationError("DIGEST_MISMATCH")
        seen.add(key)
        prev = tombstone.digest
    return prev


@dataclass(frozen=True)
class Document:
    """One synthetic record, addressed only inside its own project."""

    project_id: str
    doc_id: str
    text: str

    def __post_init__(self):
        _check_token(self.project_id, "PROJECT_ID", MAX_PROJECT_ID)
        _check_token(self.doc_id, "DOC_ID", MAX_DOC_ID)
        if (
            type(self.text) is not str
            or not self.text
            or len(self.text) > MAX_DOCUMENT_TEXT
        ):
            raise InvalidInputError("INVALID_TEXT")

    @property
    def key(self):
        return (self.project_id, self.doc_id)


@dataclass(frozen=True)
class EvalQuery:
    """One benchmark query with its relevance labels inside one project."""

    query_id: str
    project_id: str
    text: str
    relevant: frozenset
    split: str

    def __post_init__(self):
        _check_token(self.query_id, "QUERY_ID", MAX_DOC_ID)
        _check_token(self.project_id, "PROJECT_ID", MAX_PROJECT_ID)
        if (
            type(self.text) is not str
            or not self.text
            or len(self.text) > MAX_QUERY_TEXT
        ):
            raise InvalidInputError("INVALID_QUERY")
        if self.split not in SPLITS:
            raise InvalidInputError("INVALID_SPLIT")
        if type(self.relevant) is not frozenset or not self.relevant:
            raise InvalidInputError("INVALID_RELEVANT")
        for doc_id in self.relevant:
            _check_token(doc_id, "DOC_ID", MAX_DOC_ID)


@dataclass(frozen=True)
class Candidate:
    """What an adapter is allowed to see: lexical candidates of one project."""

    project_id: str
    doc_id: str
    lexical_score: float
    text: str


@dataclass(frozen=True)
class SemanticScore:
    """One adapter score, still scoped to a single project key."""

    project_id: str
    doc_id: str
    score: float


@dataclass(frozen=True)
class Hit:
    project_id: str
    doc_id: str
    rank: int
    lexical_score: float
    semantic_score: float | None
    ranker: str


@dataclass(frozen=True)
class RecallResult:
    project_id: str
    query_digest: str
    adapter: str | None
    hits: tuple


@dataclass(frozen=True)
class ErasureAudit:
    tombstones: int
    chain_digest: str
    live_index_clean: bool
    verified: bool


@dataclass(frozen=True)
class BenchmarkConfig:
    """Noise margin is kept as an exact Fraction for the claim comparison."""

    noise_margin: Fraction | float | int
    k: int = DEFAULT_K
    semantic_weight: float = 0.5

    def __post_init__(self):
        try:
            margin = (
                self.noise_margin
                if isinstance(self.noise_margin, Fraction)
                else Fraction(str(self.noise_margin))
            )
        except (TypeError, ValueError, ZeroDivisionError) as exc:
            raise InvalidInputError("INVALID_NOISE_MARGIN") from exc
        if margin < 0:
            raise InvalidInputError("INVALID_NOISE_MARGIN")
        object.__setattr__(self, "noise_margin", margin)
        if type(self.k) is not int or not 1 <= self.k <= MAX_K:
            raise InvalidInputError("INVALID_K")
        if (
            type(self.semantic_weight) not in (int, float)
            or not math.isfinite(self.semantic_weight)
            or not 0.0 <= float(self.semantic_weight) <= 1.0
        ):
            raise InvalidInputError("INVALID_WEIGHT")
        object.__setattr__(self, "semantic_weight", float(self.semantic_weight))


@dataclass(frozen=True)
class BenchmarkReport:
    split: str
    adapter_name: str | None
    queries: int
    k: int
    noise_margin: Fraction
    lexical_recall_at_k: Fraction
    semantic_recall_at_k: Fraction

    @property
    def delta(self):
        return self.semantic_recall_at_k - self.lexical_recall_at_k

    @property
    def semantic_superiority_claimed(self):
        return (
            self.split == HELD_OUT
            and self.adapter_name is not None
            and self.queries > 0
            and self.delta > self.noise_margin
        )

    def claim_statement(self):
        if not self.semantic_superiority_claimed:
            return NO_SUPERIORITY_CLAIM
        return (
            f"semantic superiority claimed on held-out split with adapter "
            f"{self.adapter_name}: delta {float(self.delta):.6f} strictly "
            f"exceeds noise margin {float(self.noise_margin):.6f}"
        )


def _minmax(values):
    if not values:
        return {}
    low = min(values.values())
    high = max(values.values())
    if high == low:
        return {key: 0.0 for key in values}
    return {key: (value - low) / (high - low) for key, value in values.items()}


def audit_recall_result(result, *, project_id, erased_keys=()):
    """Verify a recall result before release; raise on any scope violation."""
    if not isinstance(result, RecallResult):
        raise InvalidInputError("INVALID_RESULT")
    if result.project_id != project_id:
        raise CrossProjectLeakageError("CROSS_PROJECT_RESULT")
    if result.adapter is not None and type(result.adapter) is not str:
        raise AdapterContractError("INVALID_ADAPTER_NAME")
    erased = set(erased_keys)
    seen = set()
    for position, hit in enumerate(result.hits, 1):
        if not isinstance(hit, Hit):
            raise AdapterContractError("INVALID_HIT")
        if hit.project_id != project_id:
            raise CrossProjectLeakageError("CROSS_PROJECT_HIT")
        key = (hit.project_id, hit.doc_id)
        if key in erased:
            raise ErasedRecordError("ERASED_RECORD_RESURRECTION")
        if key in seen:
            raise AdapterContractError("DUPLICATE_HIT")
        if hit.rank != position:
            raise AdapterContractError("BROKEN_RANK")
        seen.add(key)
    return True


class ProjectScopedRecall:
    """Deterministic inverted index, one hard scope per query, erasures final."""

    def __init__(self, documents=()):
        self._docs = {}
        self._terms = {}
        self._postings = {}
        self._erased = {}
        self._tombstones = []
        for document in documents:
            self.add(document)

    def add(self, document):
        if not isinstance(document, Document):
            raise InvalidInputError("INVALID_DOCUMENT")
        key = document.key
        if key in self._erased:
            raise ErasedRecordError("ERASED_RECORD_RESURRECTION")
        if key in self._docs:
            raise DuplicateDocumentError("DUPLICATE_DOCUMENT")
        terms = Counter(tokenize(document.text))
        if not terms:
            raise InvalidInputError("EMPTY_DOCUMENT")
        self._docs[key] = document
        self._terms[key] = terms
        for token, count in terms.items():
            self._postings.setdefault(token, {})[key] = count

    def forget(self, project_id, doc_id, *, reason):
        """Erase one record for good and chain its verifiable tombstone."""
        _check_token(project_id, "PROJECT_ID", MAX_PROJECT_ID)
        _check_token(doc_id, "DOC_ID", MAX_DOC_ID)
        _check_reason(reason, "REASON", MAX_REASON)
        key = (project_id, doc_id)
        if key in self._erased:
            raise ErasedRecordError("ALREADY_ERASED")
        if key not in self._docs:
            raise UnknownDocumentError("UNKNOWN_DOCUMENT")
        terms = self._terms.pop(key)
        del self._docs[key]
        for token in terms:
            posting = self._postings[token]
            posting.pop(key)
            if not posting:
                del self._postings[token]
        tombstone = make_tombstone(
            project_id,
            doc_id,
            reason,
            len(self._tombstones),
            self._tombstones[-1].digest if self._tombstones else GENESIS_DIGEST,
        )
        self._tombstones.append(tombstone)
        self._erased[key] = tombstone
        return tombstone

    @property
    def tombstones(self):
        return tuple(self._tombstones)

    def is_erased(self, project_id, doc_id):
        return (project_id, doc_id) in self._erased

    def is_indexed(self, project_id, doc_id):
        return (project_id, doc_id) in self._docs

    def live_count(self, project_id=None):
        if project_id is None:
            return len(self._docs)
        return sum(1 for key in self._docs if key[0] == project_id)

    def verify_erasure(self):
        """Prove the tombstone chain and the absence of erased keys."""
        chain = verify_tombstone_chain(self._tombstones)
        if len(self._tombstones) != len(self._erased):
            raise ErasureVerificationError("TOMBSTONE_LEDGER_MISMATCH")
        for key in self._erased:
            if key in self._docs:
                raise ErasureVerificationError("ERASED_DOCUMENT_STILL_INDEXED")
            for posting in self._postings.values():
                if key in posting:
                    raise ErasureVerificationError("ERASED_TOKENS_STILL_INDEXED")
        return ErasureAudit(
            tombstones=len(self._tombstones),
            chain_digest=chain,
            live_index_clean=True,
            verified=True,
        )

    def recall(self, project_id, query_text, *, k=DEFAULT_K, adapter=None, weight=0.5):
        _check_token(project_id, "PROJECT_ID", MAX_PROJECT_ID)
        if (
            type(query_text) is not str
            or not query_text
            or len(query_text) > MAX_QUERY_TEXT
        ):
            raise InvalidInputError("INVALID_QUERY")
        if type(k) is not int or not 1 <= k <= MAX_K:
            raise InvalidInputError("INVALID_K")
        if (
            type(weight) not in (int, float)
            or not math.isfinite(weight)
            or not 0.0 <= float(weight) <= 1.0
        ):
            raise InvalidInputError("INVALID_WEIGHT")
        weight = float(weight)
        tokens = tokenize(query_text)
        pool = self._candidates(project_id, tokens)
        semantic = self._adapter_scores(adapter, project_id, query_text, pool)
        if semantic is None:
            combined = dict(pool)
            ranker = LEXICAL
        else:
            lexical_norm = _minmax(pool)
            semantic_norm = _minmax(semantic)
            combined = {
                key: (1.0 - weight) * lexical_norm[key] + weight * semantic_norm[key]
                for key in pool
            }
            ranker = adapter.name
        order = sorted(pool, key=lambda key: (-combined[key], key[0], key[1]))
        hits = tuple(
            Hit(
                project_id=project_id,
                doc_id=key[1],
                rank=position,
                lexical_score=pool[key],
                semantic_score=None if semantic is None else semantic[key],
                ranker=ranker,
            )
            for position, key in enumerate(order[:k], 1)
        )
        result = RecallResult(
            project_id=project_id,
            query_digest=hashlib.sha256(query_text.encode("utf-8")).hexdigest(),
            adapter=None if adapter is None else adapter.name,
            hits=hits,
        )
        audit_recall_result(result, project_id=project_id, erased_keys=self._erased)
        return result

    def _candidates(self, project_id, tokens):
        """Project-scoped BM25-style scores over live documents of one project."""
        if not tokens:
            return {}
        keys = [key for key in self._docs if key[0] == project_id]
        if not keys:
            return {}
        # De-duplicated in first-seen order: float sums must not depend on
        # hash-randomized set iteration to stay reproducible across processes.
        wanted = tuple(dict.fromkeys(tokens))
        document_frequency = Counter()
        for key in keys:
            terms = self._terms[key]
            for token in wanted:
                if token in terms:
                    document_frequency[token] += 1
        total = len(keys)
        scores = {}
        for key in keys:
            terms = self._terms[key]
            score = 0.0
            for token in wanted:
                tf = terms.get(token, 0)
                if not tf:
                    continue
                df = document_frequency[token]
                idf = math.log(1.0 + (total - df + 0.5) / (df + 0.5))
                score += idf * (tf * (K1 + 1.0)) / (tf + K1)
            if score > 0.0:
                scores[key] = score
        return scores

    def _adapter_scores(self, adapter, project_id, query_text, pool):
        candidates = tuple(
            Candidate(key[0], key[1], pool[key], self._docs[key].text)
            for key in sorted(pool)
        )
        if adapter is None:
            return None
        name = getattr(adapter, "name", None)
        if type(name) is not str or not name or len(name) > MAX_DOC_ID:
            raise AdapterContractError("ADAPTER_NAME")
        rescore = getattr(adapter, "rescore", None)
        if not callable(rescore):
            raise AdapterContractError("ADAPTER_CONTRACT")
        try:
            raw = rescore(project_id=project_id, query=query_text, candidates=candidates)
            items = tuple(raw)
        except Exception as exc:
            raise AdapterContractError("ADAPTER_FAILURE") from exc
        scores = {}
        for item in items:
            if not isinstance(item, SemanticScore):
                raise AdapterContractError("ADAPTER_OUTPUT")
            if item.project_id != project_id:
                raise CrossProjectLeakageError("CROSS_PROJECT_SCORE")
            key = (item.project_id, item.doc_id)
            if key in self._erased:
                raise ErasedRecordError("ERASED_RECORD_RESURRECTION")
            if key not in pool:
                raise AdapterContractError("ADAPTER_UNKNOWN_CANDIDATE")
            if key in scores:
                raise AdapterContractError("ADAPTER_DUPLICATE_SCORE")
            if (
                type(item.score) not in (int, float)
                or not math.isfinite(item.score)
                or isinstance(item.score, bool)
            ):
                raise AdapterContractError("ADAPTER_SCORE")
            scores[key] = float(item.score)
        if set(scores) != set(pool):
            raise AdapterContractError("ADAPTER_INCOMPLETE_SCORES")
        return scores


class OverlapHashRanker:
    """Pure stdlib deterministic re-scorer illustrating the adapter contract.

    It is a term-overlap stand-in, not a semantic model: it exists so the
    optional ranking path can be exercised and benchmarked reproducibly
    without any external dependency.  No semantic quality is claimed.
    """

    name = "overlap-hash-v1"

    def rescore(self, *, project_id, query, candidates):
        query_terms = Counter(tokenize(query))
        return tuple(
            SemanticScore(
                candidate.project_id,
                candidate.doc_id,
                _overlap(query_terms, Counter(tokenize(candidate.text))),
            )
            for candidate in candidates
        )


def _overlap(query_terms, doc_terms):
    dot = sum(count * doc_terms.get(token, 0) for token, count in query_terms.items())
    if not dot:
        return 0.0
    query_norm = math.sqrt(sum(count * count for count in query_terms.values()))
    doc_norm = math.sqrt(sum(count * count for count in doc_terms.values()))
    return dot / (query_norm * doc_norm)


@dataclass(frozen=True)
class SyntheticCorpus:
    seed: int
    projects: tuple
    documents: tuple
    queries: tuple


def generate_corpus(
    *,
    seed=20261226,
    project_count=3,
    docs_per_project=12,
    queries_per_project=6,
):
    """Deterministic synthetic multi-project corpus with labelled queries.

    Every project owns a private topic vocabulary, all projects share one
    filler vocabulary and reuse the same local ``doc-`` identifiers, so a
    scope or keying mistake surfaces as cross-project leakage in benchmarks.
    """
    if type(seed) is not int:
        raise InvalidInputError("INVALID_SEED")
    if type(project_count) is not int or not 1 <= project_count <= MAX_PROJECTS:
        raise InvalidInputError("INVALID_PROJECT_COUNT")
    if (
        type(docs_per_project) is not int
        or not MIN_DOCS_PER_PROJECT <= docs_per_project <= MAX_DOCS_PER_PROJECT
    ):
        raise InvalidInputError("INVALID_DOCS_PER_PROJECT")
    if (
        type(queries_per_project) is not int
        or not 1 <= queries_per_project <= docs_per_project
    ):
        raise InvalidInputError("INVALID_QUERIES_PER_PROJECT")
    rng = random.Random(seed)
    projects = []
    documents = []
    queries = []
    ordinal = 0
    for index in range(project_count):
        project_id = f"proj-{index:02d}"
        projects.append(project_id)
        project_tag = f"projtag{index:02d}"
        plan = {}
        for slot in range(docs_per_project):
            private = f"pv{index:02d}topic{slot:02d}"
            shared = f"shared{slot:02d}"
            fillers = rng.sample(COMMON_FILLERS, 3)
            text = " ".join([private, shared, *fillers, private, project_tag])
            documents.append(Document(project_id, f"doc-{slot:03d}", text))
            plan[slot] = (private, shared, fillers[0])
        for slot in sorted(rng.sample(range(docs_per_project), queries_per_project)):
            private, shared, query_filler = plan[slot]
            split = DEV if ordinal % 2 == 0 else HELD_OUT
            queries.append(
                EvalQuery(
                    f"q-{ordinal:03d}",
                    project_id,
                    f"{private} {shared} {query_filler}",
                    frozenset({f"doc-{slot:03d}"}),
                    split,
                )
            )
            ordinal += 1
    return SyntheticCorpus(
        seed=seed,
        projects=tuple(projects),
        documents=tuple(documents),
        queries=tuple(queries),
    )


def benchmark_recall(engine, queries, *, config, adapter=None, split=HELD_OUT):
    """Compare lexical-only recall with optional adapter re-ranking.

    Returns exact ``Fraction`` recalls so the claim gate compares the delta to
    the noise margin without floating-point noise.
    """
    if not isinstance(engine, ProjectScopedRecall):
        raise InvalidInputError("INVALID_ENGINE")
    if not isinstance(config, BenchmarkConfig):
        raise InvalidInputError("INVALID_CONFIG")
    if split not in SPLITS:
        raise InvalidInputError("INVALID_SPLIT")
    queries = tuple(queries)
    if any(not isinstance(query, EvalQuery) for query in queries):
        raise InvalidInputError("INVALID_QUERY_SET")
    selected = [query for query in queries if query.split == split]
    if not selected:
        raise InvalidInputError("EMPTY_SPLIT")
    adapter_name = None
    if adapter is not None:
        adapter_name = getattr(adapter, "name", None)
        if type(adapter_name) is not str or not adapter_name:
            raise AdapterContractError("ADAPTER_NAME")
    lexical_total = Fraction(0)
    semantic_total = Fraction(0)
    for query in selected:
        baseline = engine.recall(query.project_id, query.text, k=config.k)
        treated = engine.recall(
            query.project_id,
            query.text,
            k=config.k,
            adapter=adapter,
            weight=config.semantic_weight,
        )
        relevant = query.relevant
        lexical_total += Fraction(
            len({hit.doc_id for hit in baseline.hits} & relevant), len(relevant)
        )
        semantic_total += Fraction(
            len({hit.doc_id for hit in treated.hits} & relevant), len(relevant)
        )
    count = Fraction(len(selected))
    return BenchmarkReport(
        split=split,
        adapter_name=adapter_name,
        queries=len(selected),
        k=config.k,
        noise_margin=config.noise_margin,
        lexical_recall_at_k=lexical_total / count,
        semantic_recall_at_k=semantic_total / count,
    )
