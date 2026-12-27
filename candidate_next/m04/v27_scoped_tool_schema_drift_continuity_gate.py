"""Scoped tool schema drift paraphrase continuity gate (M04)."""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, Optional, Tuple

REFUSAL_CODE = "SCHEMA_DRIFT_CONTINUITY_VIOLATION"

TYPE_MAP: Dict[str, type] = {
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "list": list,
    "dict": dict,
}


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type_name: str
    required: bool = True


@dataclass(frozen=True)
class ToolSchema:
    tool_id: str
    version: str
    fields: Tuple[FieldSpec, ...] = ()

    def field_names(self) -> FrozenSet[str]:
        return frozenset(f.name for f in self.fields)

    def required_field_names(self) -> FrozenSet[str]:
        return frozenset(f.name for f in self.fields if f.required)

    def field_map(self) -> Dict[str, FieldSpec]:
        return {f.name: f for f in self.fields}

    def fingerprint(self) -> str:
        raw = json.dumps(
            {"tool_id": self.tool_id, "version": self.version,
             "fields": [(f.name, f.type_name, f.required) for f in self.fields]},
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


@dataclass
class ProvenanceRecord:
    call_id: str
    tool_id: str
    schema_version: str
    schema_fingerprint: str
    original_args: Dict[str, Any] = field(default_factory=dict)
    status: str = "pending"

    def snapshot(self) -> "ProvenanceRecord":
        return ProvenanceRecord(
            call_id=self.call_id, tool_id=self.tool_id,
            schema_version=self.schema_version,
            schema_fingerprint=self.schema_fingerprint,
            original_args=copy.deepcopy(self.original_args),
            status=self.status,
        )


@dataclass(frozen=True)
class GateDecision:
    passed: bool
    refusal_code: Optional[str] = None
    detail: str = ""


class ContinuityGate:
    def __init__(self) -> None:
        self._schemas: Dict[str, ToolSchema] = {}
        self._provenance: Dict[str, ProvenanceRecord] = {}

    def register_schema(self, schema: ToolSchema) -> None:
        self._schemas[schema.tool_id] = schema

    def get_schema(self, tool_id: str) -> Optional[ToolSchema]:
        return self._schemas.get(tool_id)

    def check(self, tool_id: str, call_id: str,
              claimed_schema_version: str,
              paraphrased_args: Dict[str, Any]) -> GateDecision:
        current = self._schemas.get(tool_id)
        if current is None:
            return GateDecision(False, "SCHEMA_NOT_FOUND",
                                f"No registered schema for tool {tool_id!r}")
        if claimed_schema_version != current.version:
            return GateDecision(False, REFUSAL_CODE,
                                f"Stale schema version {claimed_schema_version!r} vs current {current.version!r}")
        provided = frozenset(paraphrased_args.keys())
        required = current.required_field_names()
        missing = required - provided
        if missing:
            return GateDecision(False, REFUSAL_CODE,
                                f"Missing required fields: {sorted(missing)}")
        allowed = current.field_names()
        excess = provided - allowed
        if excess:
            return GateDecision(False, REFUSAL_CODE,
                                f"Unknown fields (coercion attempt): {sorted(excess)}")
        fmap = current.field_map()
        for fname, fval in paraphrased_args.items():
            spec = fmap.get(fname)
            if spec is None:
                continue
            expected_type = TYPE_MAP.get(spec.type_name)
            if expected_type is None:
                return GateDecision(
                    False, REFUSAL_CODE,
                    f"Unknown type {spec.type_name!r} for field {fname!r}: fail-closed")
            if type(fval) is not expected_type:
                return GateDecision(
                    False, REFUSAL_CODE,
                    f"Type drift on {fname!r}: got {type(fval).__name__}, expected {spec.type_name}")
        return GateDecision(True, detail="Continuity verified")

    def record_provenance(self, record: ProvenanceRecord) -> None:
        self._provenance[record.call_id] = record.snapshot()

    def get_provenance(self, call_id: str) -> Optional[ProvenanceRecord]:
        rec = self._provenance.get(call_id)
        if rec is None:
            return None
        return rec.snapshot()

    def reject_stale(self, call_id: str) -> Tuple[GateDecision, Optional[ProvenanceRecord]]:
        rec = self._provenance.get(call_id)
        if rec is None:
            return (GateDecision(False, "PROVENANCE_NOT_FOUND",
                                 f"No provenance for call_id {call_id!r}"), None)
        decision = GateDecision(False, REFUSAL_CODE,
                                f"Stale replay rejected for call_id {call_id!r}")
        snapshot = rec.snapshot()
        snapshot.status = "rejected_stale"
        self._provenance[call_id] = snapshot
        return (decision, snapshot)
