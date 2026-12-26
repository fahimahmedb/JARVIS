"""B81-M04-MODALITY-EXTRACTION-RESULT — contrat typé de résultat d'extraction.

Périmètre : ``DEV_CANDIDATE_ONLY`` (candidat DEV isolé, aucun runtime, production,
provider imbriqué, donnée privée, effet externe ni permission nouvelle).

Distinction assumée :
- B68 (entrée) fournit les candidats OCR / transcription / vision ; ce module ne
  fait aucune ingestion d'entrée ;
- B72 (consommateur) consomme le résultat ; ce module ne fait aucun dispatch ni
  consommation ;
- ce module est uniquement la couche *résultat* : il valide et conditionne un
  résultat typé à partir de candidats déjà fournis.

Règles du contrat (aucune tolérance de fabrication) :
- chaque finding est rattaché à un candidat fourni : contenu sans candidat =
  refus ``CONTENT_UNBACKED`` ; la construction directe ne peut pas plus fabriquer
  un contenu qu'un statut de complétude ;
- plage (``RegionSpan`` page/rectangle ou ``TimeSpan`` intervalle temporel)
  validée : forme stricte (finie, non vide, non inversée), borne source, axe
  cohérent avec la source et avec la modalité ;
- digest source exigé sur chaque candidat et comparé à la source déclarée
  (``SOURCE_DIGEST_MISMATCH``) ;
- ``evidence`` distingue ``OBSERVED`` (extraction) de ``INTERPRETIVE``
  (interprétation) : un candidat interprétatif ne couvre jamais une plage et ne
  peut donc jamais rendre le résultat ``COMPLETE`` ;
- candidats contradictoires (même modalité, même nature de preuve, chevauchement
  de plage, contenus distincts) : paire exclue des findings et de la couverture,
  consignée dans ``conflicts`` ;
- ``missing`` doit décrire exactement les plages d'étendue sans extraction
  observée admissible (sous-déclaration, recouvrement d'une couverture ou
  déclaration hors étendue = refus) ;
- complétude ``COMPLETE`` / ``PARTIAL`` / ``ABSENT`` dérivée uniquement de la
  couverture observée, jamais déclarée par le fournisseur ;
- aucune preuve de moteur fabriquée : un claim moteur exige une pièce probante
  fournie dont le digest correspond ; le statut reste ``RECORDED_UNVERIFIED`` et
  n'est pas un champ constructible.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple, Union

SCHEMA = "B81-M04-MODALITY-EXTRACTION-RESULT/1"

ENGINE_PROOF_STATUS = "RECORDED_UNVERIFIED"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

SpanKind = str  # "region" | "time"


class RefusalCode(str, Enum):
    INVALID_SOURCE_DIGEST = "INVALID_SOURCE_DIGEST"
    INVALID_SOURCE_SPEC = "INVALID_SOURCE_SPEC"
    SOURCE_DIGEST_MISMATCH = "SOURCE_DIGEST_MISMATCH"
    INVALID_RANGE = "INVALID_RANGE"
    RANGE_OUT_OF_SOURCE = "RANGE_OUT_OF_SOURCE"
    SPAN_KIND_MISMATCH = "SPAN_KIND_MISMATCH"
    MODALITY_SPAN_MISMATCH = "MODALITY_SPAN_MISMATCH"
    INVALID_EXTENT = "INVALID_EXTENT"
    INVALID_CANDIDATE = "INVALID_CANDIDATE"
    DUPLICATE_CANDIDATE_ID = "DUPLICATE_CANDIDATE_ID"
    INVALID_CONFIDENCE = "INVALID_CONFIDENCE"
    INVALID_EVIDENCE = "INVALID_EVIDENCE"
    INVALID_MODALITY = "INVALID_MODALITY"
    INVALID_ENGINE_CLAIM = "INVALID_ENGINE_CLAIM"
    ENGINE_PROOF_UNBACKED = "ENGINE_PROOF_UNBACKED"
    ENGINE_PROOF_UNATTRIBUTED = "ENGINE_PROOF_UNATTRIBUTED"
    ENGINE_PROOF_DIGEST_MISMATCH = "ENGINE_PROOF_DIGEST_MISMATCH"
    CONTENT_DIGEST_MISMATCH = "CONTENT_DIGEST_MISMATCH"
    CONTENT_UNBACKED = "CONTENT_UNBACKED"
    MISSING_RANGE_OVERLAPS_COVERAGE = "MISSING_RANGE_OVERLAPS_COVERAGE"
    MISSING_RANGE_OUT_OF_EXTENT = "MISSING_RANGE_OUT_OF_EXTENT"
    MISSING_RANGE_UNDERREPORTED = "MISSING_RANGE_UNDERREPORTED"
    COMPLETENESS_MISMATCH = "COMPLETENESS_MISMATCH"
    INVALID_SCHEMA = "INVALID_SCHEMA"
    INVALID_RESULT = "INVALID_RESULT"
    FINDING_SET_MISMATCH = "FINDING_SET_MISMATCH"
    CONFLICT_SET_MISMATCH = "CONFLICT_SET_MISMATCH"
    PROVENANCE_MISMATCH = "PROVENANCE_MISMATCH"


class Refusal(Exception):
    """Refus typé du contrat (aucun contournement silencieux)."""

    def __init__(self, code: RefusalCode, detail: str = "") -> None:
        super().__init__(f"{code.value}: {detail}" if detail else code.value)
        self.code = code
        self.detail = detail


class Modality(str, Enum):
    OCR = "ocr"
    TRANSCRIPT = "transcript"
    VISION = "vision"


class EvidenceKind(str, Enum):
    OBSERVED = "observed"
    INTERPRETIVE = "interpretive"


class Completeness(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    ABSENT = "absent"


def content_digest(content: str) -> str:
    """Digest SHA-256 canonique d'un contenu textuel (UTF-8)."""
    if not isinstance(content, str):
        raise Refusal(RefusalCode.INVALID_CANDIDATE, "content doit être un str")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _check_sha256(value: object, code: RefusalCode, field_name: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.match(value):
        raise Refusal(code, f"{field_name}: digest sha256 hexadécimal bas-de-casse attendu")


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_finite(value: object, field_name: str) -> float:
    if not _is_number(value) or not math.isfinite(float(value)):
        raise Refusal(RefusalCode.INVALID_RANGE, f"{field_name}: nombre fini attendu")
    return float(value)


@dataclass(frozen=True)
class RegionSpan:
    """Plage spatiale : page (index 0-based) et rectangle [x0,y0,x1,y1[ dedans."""

    page: int
    x0: float
    y0: float
    x1: float
    y1: float

    def __post_init__(self) -> None:
        if isinstance(self.page, bool) or not isinstance(self.page, int) or self.page < 0:
            raise Refusal(RefusalCode.INVALID_RANGE, "page: entier >= 0 attendu")
        for name in ("x0", "y0", "x1", "y1"):
            _check_finite(getattr(self, name), name)
        if not (0.0 <= float(self.x0) < float(self.x1)) or not (0.0 <= float(self.y0) < float(self.y1)):
            raise Refusal(RefusalCode.INVALID_RANGE, "rectangle vide ou inversé")

    @property
    def kind(self) -> SpanKind:
        return "region"

    def box(self) -> Tuple[float, float, float, float]:
        return (float(self.x0), float(self.y0), float(self.x1), float(self.y1))

    @property
    def group(self) -> int:
        return self.page


@dataclass(frozen=True)
class TimeSpan:
    """Plage temporelle : intervalle [start_s, end_s[ en secondes."""

    start_s: float
    end_s: float

    def __post_init__(self) -> None:
        _check_finite(self.start_s, "start_s")
        _check_finite(self.end_s, "end_s")
        if not (0.0 <= float(self.start_s) < float(self.end_s)):
            raise Refusal(RefusalCode.INVALID_RANGE, "intervalle vide ou inversé")

    @property
    def kind(self) -> SpanKind:
        return "time"

    def box(self) -> Tuple[float, float, float, float]:
        return (float(self.start_s), 0.0, float(self.end_s), 1.0)

    @property
    def group(self) -> int:
        return 0


Span = Union[RegionSpan, TimeSpan]


@dataclass(frozen=True)
class SourceSpec:
    """Source d'extraction : digest canonique + bornes physiques de l'étendue."""

    sha256: str
    span_kind: SpanKind
    page_count: Optional[int] = None
    page_width: Optional[float] = None
    page_height: Optional[float] = None
    duration_s: Optional[float] = None

    def __post_init__(self) -> None:
        _check_sha256(self.sha256, RefusalCode.INVALID_SOURCE_DIGEST, "sha256")
        if self.span_kind not in ("region", "time"):
            raise Refusal(RefusalCode.INVALID_SOURCE_SPEC, "span_kind: 'region' ou 'time'")
        if self.span_kind == "region":
            if isinstance(self.page_count, bool) or not isinstance(self.page_count, int) or self.page_count < 1:
                raise Refusal(RefusalCode.INVALID_SOURCE_SPEC, "page_count: entier >= 1 attendu")
            if not _is_number(self.page_width) or float(self.page_width) <= 0.0:
                raise Refusal(RefusalCode.INVALID_SOURCE_SPEC, "page_width: > 0 attendu")
            if not _is_number(self.page_height) or float(self.page_height) <= 0.0:
                raise Refusal(RefusalCode.INVALID_SOURCE_SPEC, "page_height: > 0 attendu")
            if self.duration_s is not None:
                raise Refusal(RefusalCode.INVALID_SOURCE_SPEC, "duration_s incompatible avec une source 'region'")
        else:
            if not _is_number(self.duration_s) or float(self.duration_s) <= 0.0:
                raise Refusal(RefusalCode.INVALID_SOURCE_SPEC, "duration_s: > 0 attendu")
            if self.page_count is not None or self.page_width is not None or self.page_height is not None:
                raise Refusal(RefusalCode.INVALID_SOURCE_SPEC, "bornes de page incompatibles avec une source 'time'")


@dataclass(frozen=True)
class EngineClaim:
    """Claim de moteur d'extraction (jamais vérifiable par ce contrat)."""

    engine_id: str
    engine_version: str

    def __post_init__(self) -> None:
        if not isinstance(self.engine_id, str) or not self.engine_id.strip():
            raise Refusal(RefusalCode.INVALID_ENGINE_CLAIM, "engine_id non vide attendu")
        if not isinstance(self.engine_version, str) or not self.engine_version.strip():
            raise Refusal(RefusalCode.INVALID_ENGINE_CLAIM, "engine_version non vide attendu")


@dataclass(frozen=True)
class EngineProof:
    """Pièce probante fournie (artefact + digest déclaré)."""

    artifact: bytes
    proof_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.artifact, bytes) or not self.artifact:
            raise Refusal(RefusalCode.INVALID_ENGINE_CLAIM, "artifact bytes non vide attendu")
        _check_sha256(self.proof_sha256, RefusalCode.INVALID_ENGINE_CLAIM, "proof_sha256")
        if hashlib.sha256(self.artifact).hexdigest() != self.proof_sha256:
            raise Refusal(RefusalCode.ENGINE_PROOF_DIGEST_MISMATCH, "digest de la pièce probante incohérent")


@dataclass(frozen=True)
class CandidateRecord:
    """Candidat fourni (B68-agnostic) : le seul admissible pour un finding."""

    candidate_id: str
    modality: Modality
    span: Span
    content: str
    content_sha256: str
    evidence: EvidenceKind
    confidence: float
    source_sha256: str
    engine: Optional[EngineClaim] = None
    engine_proof: Optional[EngineProof] = None

    def __post_init__(self) -> None:
        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise Refusal(RefusalCode.INVALID_CANDIDATE, "candidate_id non vide attendu")
        if not isinstance(self.modality, Modality):
            raise Refusal(RefusalCode.INVALID_MODALITY, "Modality attendu")
        if not isinstance(self.span, (RegionSpan, TimeSpan)):
            raise Refusal(RefusalCode.INVALID_RANGE, "RegionSpan ou TimeSpan attendu")
        if not isinstance(self.content, str) or not self.content:
            raise Refusal(RefusalCode.INVALID_CANDIDATE, "content non vide attendu")
        _check_sha256(self.content_sha256, RefusalCode.INVALID_CANDIDATE, "content_sha256")
        if content_digest(self.content) != self.content_sha256:
            raise Refusal(RefusalCode.CONTENT_DIGEST_MISMATCH, "content_sha256 ne correspond pas au contenu")
        if not isinstance(self.evidence, EvidenceKind):
            raise Refusal(RefusalCode.INVALID_EVIDENCE, "EvidenceKind attendu")
        if not _is_number(self.confidence) or not math.isfinite(float(self.confidence)):
            raise Refusal(RefusalCode.INVALID_CONFIDENCE, "confiance: nombre fini attendu")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise Refusal(RefusalCode.INVALID_CONFIDENCE, "confiance hors [0, 1]")
        _check_sha256(self.source_sha256, RefusalCode.INVALID_SOURCE_DIGEST, "source_sha256")
        if self.modality is Modality.TRANSCRIPT and not isinstance(self.span, TimeSpan):
            raise Refusal(RefusalCode.MODALITY_SPAN_MISMATCH, "transcription: TimeSpan attendu")
        if self.modality is Modality.OCR and not isinstance(self.span, RegionSpan):
            raise Refusal(RefusalCode.MODALITY_SPAN_MISMATCH, "OCR: RegionSpan attendu")
        if self.engine is None and self.engine_proof is not None:
            raise Refusal(RefusalCode.ENGINE_PROOF_UNATTRIBUTED, "pièce probante sans claim moteur")
        if self.engine is not None and self.engine_proof is None:
            raise Refusal(RefusalCode.ENGINE_PROOF_UNBACKED, "claim moteur sans pièce probante fournie")


@dataclass(frozen=True)
class Finding:
    """Contenu extrait, strictement rattaché à un candidat fourni."""

    candidate_id: str
    modality: Modality
    span: Span
    content: str
    content_sha256: str
    evidence: EvidenceKind
    confidence: float
    source_sha256: str


@dataclass(frozen=True)
class Conflict:
    """Contradiction non arbitrée entre candidats de même modalité/nature."""

    modality: Modality
    evidence: EvidenceKind
    span: Span
    contents: Tuple[str, ...]
    candidate_ids: Tuple[str, ...]


@dataclass(frozen=True)
class EngineProvenance:
    """Provenance moteur restituée ; le statut n'est pas un champ constructible."""

    candidate_id: str
    engine_id: str
    engine_version: str
    proof_sha256: str

    @property
    def proof_status(self) -> str:
        return ENGINE_PROOF_STATUS


@dataclass(frozen=True)
class ExtractionResult:
    """Résultat typé ; son état interne ne peut être qu'un état calculé cohérent."""

    source: SourceSpec
    extent: Tuple[Span, ...]
    completeness: Completeness
    findings: Tuple[Finding, ...]
    missing: Tuple[Span, ...]
    conflicts: Tuple[Conflict, ...]
    candidates: Tuple[CandidateRecord, ...]
    provenance: Tuple[EngineProvenance, ...]
    schema: str = SCHEMA

    def __post_init__(self) -> None:
        if self.schema != SCHEMA:
            raise Refusal(RefusalCode.INVALID_SCHEMA, f"schéma attendu {SCHEMA}")
        if not isinstance(self.source, SourceSpec):
            raise Refusal(RefusalCode.INVALID_RESULT, "source: SourceSpec attendu")
        for collection, type_ in (
            (self.extent, (RegionSpan, TimeSpan)),
            (self.findings, Finding),
            (self.missing, (RegionSpan, TimeSpan)),
            (self.conflicts, Conflict),
            (self.candidates, CandidateRecord),
            (self.provenance, EngineProvenance),
        ):
            if not isinstance(collection, tuple) or not all(isinstance(item, type_) for item in collection):
                raise Refusal(RefusalCode.INVALID_RESULT, f"collection typée {type_} attendue")
        _validate_candidates(self.source, self.candidates)
        backed_ids = {c.candidate_id for c in self.candidates}
        for finding in self.findings:
            origin = next((c for c in self.candidates if c.candidate_id == finding.candidate_id), None)
            if origin is None or _finding_of(origin) != finding:
                raise Refusal(
                    RefusalCode.CONTENT_UNBACKED,
                    f"finding {finding.candidate_id!r} sans candidat fourni identique",
                )
        if len({f.candidate_id for f in self.findings}) != len(self.findings):
            raise Refusal(RefusalCode.FINDING_SET_MISMATCH, "findings dupliqués")
        if not {f.candidate_id for f in self.findings} <= backed_ids:
            raise Refusal(RefusalCode.CONTENT_UNBACKED, "finding sans candidat")
        expected = _compose_fields(
            self.source,
            self.candidates,
            declared_missing=self.missing,
            extent=self.extent,
        )
        if self.completeness != expected["completeness"]:
            raise Refusal(
                RefusalCode.COMPLETENESS_MISMATCH,
                f"complétude déclarée {self.completeness!s} ≠ complétude calculée {expected['completeness']!s}",
            )
        if self.findings != expected["findings"]:
            raise Refusal(RefusalCode.FINDING_SET_MISMATCH, "findings != candidats admissibles")
        if self.conflicts != expected["conflicts"]:
            raise Refusal(RefusalCode.CONFLICT_SET_MISMATCH, "conflicts != contradictions calculées")
        if self.provenance != expected["provenance"]:
            raise Refusal(RefusalCode.PROVENANCE_MISMATCH, "provenance != claims admissibles")


# --------------------------------------------------------------------------- #
# géométrie des plages (recouvrement exact sur grille, aucun flou)
# --------------------------------------------------------------------------- #

Box = Tuple[float, float, float, float]


def _box_of(span: Span) -> Box:
    return span.box()


def _contains(outer: Box, inner: Box) -> bool:
    return outer[0] <= inner[0] and outer[1] <= inner[1] and outer[2] >= inner[2] and outer[3] >= inner[3]


def _overlaps(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _cell_to_span(cell: Box, span_kind: SpanKind, group: int) -> Span:
    if span_kind == "time":
        return TimeSpan(cell[0], cell[2])
    return RegionSpan(group, cell[0], cell[1], cell[2], cell[3])


def _span_key(span: Span) -> Tuple[float, ...]:
    if isinstance(span, RegionSpan):
        return (0.0, float(span.page), span.x0, span.y0, span.x1, span.y1)
    return (1.0, span.start_s, span.end_s)


def _candidate_key(candidate: CandidateRecord) -> Tuple[object, ...]:
    return (_span_key(candidate.span), candidate.candidate_id)


def _cells_for_group(
    extent_boxes: Sequence[Box],
    covered_boxes: Sequence[Box],
    declared_boxes: Sequence[Box],
) -> Tuple[Tuple[Box, ...], Tuple[Box, ...]]:
    """Cellules élémentaires : (plages non couvertes dans l'étendue, cellules déclarées)."""
    all_boxes = tuple(extent_boxes) + tuple(covered_boxes) + tuple(declared_boxes)
    if not all_boxes:
        return ((), ())
    xs = sorted({b[0] for b in all_boxes} | {b[2] for b in all_boxes})
    ys = sorted({b[1] for b in all_boxes} | {b[3] for b in all_boxes})
    gap: List[Box] = []
    declared: List[Box] = []
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            cell = (xs[i], ys[j], xs[i + 1], ys[j + 1])
            is_covered = any(_contains(b, cell) for b in covered_boxes)
            in_extent = any(_contains(b, cell) for b in extent_boxes)
            is_declared = any(_contains(b, cell) for b in declared_boxes)
            if in_extent and not is_covered:
                gap.append(cell)
            if is_declared:
                declared.append(cell)
    return (tuple(gap), tuple(declared))


def _check_span_in_source(span: Span, source: SourceSpec) -> None:
    if source.span_kind == "time":
        if not isinstance(span, TimeSpan):
            raise Refusal(RefusalCode.SPAN_KIND_MISMATCH, "source 'time': TimeSpan attendu")
        if span.end_s > float(source.duration_s):
            raise Refusal(RefusalCode.RANGE_OUT_OF_SOURCE, "intervalle au-delà de la durée source")
    else:
        if not isinstance(span, RegionSpan):
            raise Refusal(RefusalCode.SPAN_KIND_MISMATCH, "source 'region': RegionSpan attendu")
        if (
            span.page >= source.page_count
            or span.x1 > float(source.page_width)
            or span.y1 > float(source.page_height)
        ):
            raise Refusal(RefusalCode.RANGE_OUT_OF_SOURCE, "rectangle hors bornes source")


def _validate_extent(extent: Sequence[Span], source: SourceSpec) -> Tuple[Span, ...]:
    extent = tuple(extent)
    if not extent:
        raise Refusal(RefusalCode.INVALID_EXTENT, "étendue vide")
    for span in extent:
        _check_span_in_source(span, source)
    return extent


def _validate_candidates(source: SourceSpec, candidates: Sequence[CandidateRecord]) -> Tuple[CandidateRecord, ...]:
    candidates = tuple(candidates)
    ids = [c.candidate_id for c in candidates]
    if len(set(ids)) != len(ids):
        raise Refusal(RefusalCode.DUPLICATE_CANDIDATE_ID, "identifiants de candidats dupliqués")
    for candidate in candidates:
        if not isinstance(candidate, CandidateRecord):
            raise Refusal(RefusalCode.INVALID_CANDIDATE, "CandidateRecord attendu")
        if candidate.source_sha256 != source.sha256:
            raise Refusal(
                RefusalCode.SOURCE_DIGEST_MISMATCH,
                f"candidat {candidate.candidate_id!r} rattaché à une autre source",
            )
        _check_span_in_source(candidate.span, source)
    return candidates


def _finding_of(candidate: CandidateRecord) -> Finding:
    return Finding(
        candidate_id=candidate.candidate_id,
        modality=candidate.modality,
        span=candidate.span,
        content=candidate.content,
        content_sha256=candidate.content_sha256,
        evidence=candidate.evidence,
        confidence=candidate.confidence,
        source_sha256=candidate.source_sha256,
    )


def _detect_conflicts(
    candidates: Sequence[CandidateRecord],
) -> Tuple[Tuple[Conflict, ...], FrozenSet[str]]:
    """Contradictions : même modalité/nature, chevauchement, contenus distincts."""
    conflicts: List[Conflict] = []
    conflicted: set = set()
    ordered = sorted(candidates, key=_candidate_key)
    for index, left in enumerate(ordered):
        for right in ordered[index + 1 :]:
            if left.modality is not right.modality or left.evidence is not right.evidence:
                continue
            if left.span.group != right.span.group:
                continue
            a, b = _box_of(left.span), _box_of(right.span)
            if not _overlaps(a, b) or left.content == right.content:
                continue
            inter = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
            pair_ids = tuple(sorted((left.candidate_id, right.candidate_id)))
            pair_contents = tuple(sorted((left.content, right.content)))
            conflicts.append(
                Conflict(
                    modality=left.modality,
                    evidence=left.evidence,
                    span=_cell_to_span(inter, left.span.kind, left.span.group),
                    contents=pair_contents,
                    candidate_ids=pair_ids,
                )
            )
            conflicted.update(pair_ids)
    conflicts.sort(key=lambda c: (_span_key(c.span), c.candidate_ids, c.contents))
    return (tuple(conflicts), frozenset(conflicted))


def _compose_fields(
    source: SourceSpec,
    candidates: Sequence[CandidateRecord],
    declared_missing: Sequence[Span],
    extent: Sequence[Span],
) -> Dict[str, object]:
    """Calcule l'état du résultat ; ne choisit jamais un contenu contradictoire."""
    candidates = _validate_candidates(source, candidates)
    declared = tuple(declared_missing)
    for span in declared:
        _check_span_in_source(span, source)
    extent = _validate_extent(extent, source)

    conflicts, conflicted_ids = _detect_conflicts(candidates)
    accepted = [c for c in sorted(candidates, key=_candidate_key) if c.candidate_id not in conflicted_ids]
    findings = tuple(_finding_of(c) for c in accepted)
    covered = [_box_of(c.span) for c in accepted if c.evidence is EvidenceKind.OBSERVED]
    covered_by_group: Dict[int, List[Box]] = {}
    for candidate in accepted:
        if candidate.evidence is EvidenceKind.OBSERVED:
            covered_by_group.setdefault(candidate.span.group, []).append(_box_of(candidate.span))

    declared_boxes = [_box_of(s) for s in declared]
    for box in declared_boxes:
        if any(_overlaps(box, cb) for cb in covered):
            raise Refusal(
                RefusalCode.MISSING_RANGE_OVERLAPS_COVERAGE,
                "plage déclarée manquante recouvrant une extraction observée",
            )

    extent_by_group: Dict[int, List[Box]] = {}
    declared_by_group: Dict[int, List[Box]] = {}
    for span in extent:
        extent_by_group.setdefault(span.group, []).append(_box_of(span))
    for span in declared:
        declared_by_group.setdefault(span.group, []).append(_box_of(span))

    gap_cells: List[Tuple[int, Box]] = []
    declared_cells: set = set()
    for group in sorted(set(extent_by_group) | set(covered_by_group) | set(declared_by_group)):
        gaps, declared_group_cells = _cells_for_group(
            extent_by_group.get(group, []),
            covered_by_group.get(group, []),
            declared_by_group.get(group, []),
        )
        gap_cells.extend((group, cell) for cell in gaps)
        declared_cells.update((group, cell) for cell in declared_group_cells)

    gap_set = {(group, cell) for group, cell in gap_cells}
    if declared_cells - gap_set:
        raise Refusal(
            RefusalCode.MISSING_RANGE_OUT_OF_EXTENT,
            "plage déclarée manquante hors de l'étendue ou déjà extraite",
        )
    if gap_set - declared_cells:
        raise Refusal(
            RefusalCode.MISSING_RANGE_UNDERREPORTED,
            "plages d'étendue sans extraction observée non déclarées manquantes",
        )

    missing = tuple(
        sorted(
            (_cell_to_span(cell, source.span_kind, group) for group, cell in gap_cells),
            key=_span_key,
        )
    )
    if not findings:
        completeness = Completeness.ABSENT
    elif not gap_cells and not conflicts:
        completeness = Completeness.COMPLETE
    else:
        completeness = Completeness.PARTIAL
    provenance = tuple(
        EngineProvenance(
            candidate_id=c.candidate_id,
            engine_id=c.engine.engine_id,
            engine_version=c.engine.engine_version,
            proof_sha256=c.engine_proof.proof_sha256,
        )
        for c in accepted
        if c.engine is not None
    )
    return {
        "completeness": completeness,
        "findings": findings,
        "missing": missing,
        "conflicts": conflicts,
        "provenance": provenance,
    }


def build_result(
    source: SourceSpec,
    candidates: Sequence[CandidateRecord],
    declared_missing: Sequence[Span],
    extent: Sequence[Span],
) -> ExtractionResult:
    """Conditionne un résultat typé à partir de candidats fournis.

    ``extent`` est l'étendue explicitement couverte par la mission ;
    ``declared_missing`` est la déclaration du producteur ; elle doit coïncider
    exactement avec les plages d'étendue sans extraction observée admissible.
    """
    fields_map = _compose_fields(source, candidates, declared_missing=declared_missing, extent=extent)
    return ExtractionResult(
        source=source,
        extent=tuple(extent),
        completeness=fields_map["completeness"],
        findings=fields_map["findings"],
        missing=fields_map["missing"],
        conflicts=fields_map["conflicts"],
        candidates=tuple(candidates),
        provenance=fields_map["provenance"],
    )


__all__ = [
    "SCHEMA",
    "ENGINE_PROOF_STATUS",
    "Completeness",
    "Conflict",
    "CandidateRecord",
    "EngineClaim",
    "EngineProof",
    "EngineProvenance",
    "EvidenceKind",
    "ExtractionResult",
    "Finding",
    "Modality",
    "Refusal",
    "RefusalCode",
    "RegionSpan",
    "SourceSpec",
    "Span",
    "TimeSpan",
    "build_result",
    "content_digest",
]
