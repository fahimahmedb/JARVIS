"""Fail-closed, reversible configuration rollback planning (R09 candidate).

This module is a pure stdlib guard for M01 ``release_inventory`` documents.  It
binds a rollback plan to an exact inventory, compares the observed and target
SHA-256 values, requires an explicit inverse for every step, and computes a
safe dependency order.  Dependencies are restored *after* their dependents.

The public ``apply_*`` functions are authorization gates, not executors: they
return a decision only and never write configuration, invoke a command, access
the network, or mutate their inputs.  ``approved`` means ready for a separate
executor; ``executed`` and ``production_mutated`` are always false.

Expected plan shape::

    {
      "plan_id": "restore-v1",
      "reversible": True,
      "inventory_sha256": inventory["inventory_sha256"],
      "steps": [{
        "path": "etc/app.conf",
        "dependencies": ["etc/database.conf"],
        "from_sha256": "<observed current content SHA-256>",
        "to_sha256": "<target content SHA-256 in the inventory>",
        "undo": {
          "path": "etc/app.conf",
          "from_sha256": "<same as the step's to_sha256>",
          "to_sha256": "<same as the step's from_sha256>"
        }
      }]
    }

An optional top-level ``rollback_order`` is checked against the computed order;
it is never trusted as a substitute for graph validation.  Inventory hashing
uses exactly the canonical JSON projection of M01 ``release_inventory/1``.
This proves internal consistency, not authenticity: admission of an inventory
source remains the caller's responsibility.

References: PRODUCT:F05 and PRODUCT:F06.  DEV candidate only; no product
qualification or live rollback claim.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SCHEMA = "jarvis.v27_rollback_safety_guard/1"
INVENTORY_SCHEMA = "jarvis.release_inventory/1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F06")

READY = "READY_NOT_EXECUTED"
BLOCKED = "BLOCKED"
CONTAINMENT_VALUES = frozenset({"package-contained", "external-ref"})

CODE_INVALID_PLAN = "INVALID_PLAN"
CODE_PLAN_NOT_REVERSIBLE = "PLAN_NOT_REVERSIBLE"
CODE_EMPTY_PLAN = "EMPTY_ROLLBACK_PLAN"
CODE_INVALID_STEP = "INVALID_ROLLBACK_STEP"
CODE_DUPLICATE_STEP = "DUPLICATE_ROLLBACK_STEP"
CODE_INVALID_STEP_CHECKSUM = "INVALID_STEP_CHECKSUM"
CODE_MISSING_UNDO = "MISSING_UNDO_STEP"
CODE_NON_REVERSIBLE_STEP = "NON_REVERSIBLE_STEP"
CODE_INVALID_DEPENDENCY = "INVALID_DEPENDENCY"
CODE_UNKNOWN_DEPENDENCY = "UNKNOWN_DEPENDENCY"
CODE_DEPENDENCY_CYCLE = "DEPENDENCY_CYCLE"
CODE_ORDER_MISMATCH = "ROLLBACK_ORDER_MISMATCH"
CODE_INVALID_INVENTORY = "INVALID_INVENTORY"
CODE_INVALID_INVENTORY_ENTRY = "INVALID_INVENTORY_ENTRY"
CODE_DUPLICATE_INVENTORY_PATH = "DUPLICATE_INVENTORY_PATH"
CODE_INVENTORY_MISMATCH = "INVENTORY_CHECKSUM_MISMATCH"
CODE_INVENTORY_BINDING = "INVENTORY_BINDING_MISMATCH"
CODE_INVALID_CURRENT_STATE = "INVALID_CURRENT_STATE"
CODE_MISSING_CURRENT_STATE = "MISSING_CURRENT_STATE"
CODE_CURRENT_MISMATCH = "CURRENT_CHECKSUM_MISMATCH"
CODE_TARGET_MISSING = "TARGET_NOT_IN_INVENTORY"
CODE_TARGET_MISMATCH = "TARGET_CHECKSUM_MISMATCH"

_HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")
_ABSOLUTE = re.compile(r"^(?:/|[A-Za-z]:)")


@dataclass(frozen=True)
class RollbackIssue:
    """One stable, machine-readable reason that authorization is refused."""

    code: str
    path: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "detail": self.detail}


@dataclass(frozen=True)
class RollbackDecision:
    """Pure authorization result; an approved decision still executes nothing."""

    status: str
    rollback_order: tuple[str, ...]
    issues: tuple[RollbackIssue, ...]
    plan_sha256: str | None

    @property
    def approved(self) -> bool:
        return self.status == READY and not self.issues

    @property
    def executed(self) -> bool:
        return False

    @property
    def production_mutated(self) -> bool:
        return False

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(issue.code for issue in self.issues)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "status": self.status,
            "approved": self.approved,
            "executed": False,
            "production_mutated": False,
            "plan_sha256": self.plan_sha256,
            "rollback_order": list(self.rollback_order),
            "issues": [issue.as_dict() for issue in self.issues],
            "error_codes": list(self.error_codes),
        }

    # M01 integrations commonly call their JSON projection ``to_payload``.
    to_payload = as_dict


@dataclass(frozen=True)
class _Step:
    path: str
    from_sha256: str | None
    to_sha256: str | None
    dependencies: tuple[str, ...]


def canonical_json(value: Any) -> str:
    """Canonical JSON semantics shared with M01 and ``jarvis.core``."""

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inventory_checksum(inventory: Mapping) -> str:
    """Recompute the exact M01 ``inventory_sha256`` projection."""

    payload = {
        "schema": inventory["schema"],
        "source_version": inventory["source_version"],
        "files": list(inventory["files"]),
    }
    return sha256_hex(canonical_json(payload).encode("utf-8"))


def _digest(value: Any) -> str | None:
    if isinstance(value, str) and _HEX64.fullmatch(value):
        return value.lower()
    return None


def _valid_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if "\\" in value or _ABSOLUTE.match(value):
        return False
    return all(segment not in ("", ".", "..") for segment in value.split("/"))


def _issue(code: str, path: str, detail: str) -> RollbackIssue:
    return RollbackIssue(code=code, path=path, detail=detail)


def _safe_plan_checksum(plan: Any) -> str | None:
    if not isinstance(plan, Mapping):
        return None
    try:
        return sha256_hex(canonical_json(plan).encode("utf-8"))
    except (TypeError, ValueError, OverflowError):
        return None


def _validate_inventory(inventory: Any) -> tuple[dict[str, str], list[RollbackIssue]]:
    issues: list[RollbackIssue] = []
    if not isinstance(inventory, Mapping):
        return {}, [_issue(CODE_INVALID_INVENTORY, "inventory", "Inventory must be a mapping.")]

    if inventory.get("schema") != INVENTORY_SCHEMA:
        issues.append(_issue(
            CODE_INVALID_INVENTORY,
            "inventory.schema",
            f"Expected {INVENTORY_SCHEMA!r}.",
        ))
    source_version = inventory.get("source_version")
    if not isinstance(source_version, str) or not source_version.strip():
        issues.append(_issue(
            CODE_INVALID_INVENTORY,
            "inventory.source_version",
            "A non-empty source version is required.",
        ))

    try:
        computed = inventory_checksum(inventory)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        issues.append(_issue(
            CODE_INVALID_INVENTORY,
            "inventory",
            f"Canonical inventory checksum cannot be computed: {exc}",
        ))
    else:
        if inventory.get("inventory_sha256") != computed:
            issues.append(_issue(
                CODE_INVENTORY_MISMATCH,
                "inventory.inventory_sha256",
                "Declared inventory checksum does not match its canonical contents.",
            ))

    entries = inventory.get("files")
    if not isinstance(entries, (list, tuple)):
        issues.append(_issue(
            CODE_INVALID_INVENTORY,
            "inventory.files",
            "Inventory files must be a list or tuple.",
        ))
        return {}, issues

    index: dict[str, str] = {}
    for position, entry in enumerate(entries):
        where = f"inventory.files[{position}]"
        if not isinstance(entry, Mapping):
            issues.append(_issue(CODE_INVALID_INVENTORY_ENTRY, where, "Entry must be a mapping."))
            continue
        path = entry.get("path")
        if not _valid_path(path):
            issues.append(_issue(
                CODE_INVALID_INVENTORY_ENTRY,
                f"{where}.path",
                "A normalized, relative, non-traversing path is required.",
            ))
            continue
        digest = _digest(entry.get("sha256"))
        size = entry.get("size")
        containment = entry.get("containment")
        file_version = entry.get("source_version")
        if (
            digest is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
            or containment not in CONTAINMENT_VALUES
            or not isinstance(file_version, str)
            or not file_version.strip()
        ):
            issues.append(_issue(
                CODE_INVALID_INVENTORY_ENTRY,
                where,
                "Digest, size, containment, or source_version is invalid.",
            ))
            continue
        if path in index:
            issues.append(_issue(
                CODE_DUPLICATE_INVENTORY_PATH,
                path,
                "An artifact path may occur only once in the inventory.",
            ))
            continue
        index[path] = digest
    return index, issues


def _parse_steps(plan: Mapping) -> tuple[list[_Step], list[RollbackIssue]]:
    issues: list[RollbackIssue] = []
    entries = plan.get("steps")
    if not isinstance(entries, (list, tuple)):
        return [], [_issue(CODE_INVALID_PLAN, "plan.steps", "Steps must be a list or tuple.")]
    if not entries:
        return [], [_issue(CODE_EMPTY_PLAN, "plan.steps", "A rollback needs at least one step.")]

    steps: list[_Step] = []
    seen: set[str] = set()
    for position, entry in enumerate(entries):
        where = f"plan.steps[{position}]"
        if not isinstance(entry, Mapping):
            issues.append(_issue(CODE_INVALID_STEP, where, "Step must be a mapping."))
            continue
        path = entry.get("path")
        if not _valid_path(path):
            issues.append(_issue(
                CODE_INVALID_STEP,
                f"{where}.path",
                "A normalized, relative, non-traversing path is required.",
            ))
            continue
        if path in seen:
            issues.append(_issue(
                CODE_DUPLICATE_STEP,
                path,
                "A configuration path may occur only once in a plan.",
            ))
            continue
        seen.add(path)

        from_digest = _digest(entry.get("from_sha256"))
        to_digest = _digest(entry.get("to_sha256"))
        if from_digest is None or to_digest is None:
            issues.append(_issue(
                CODE_INVALID_STEP_CHECKSUM,
                path,
                "Both from_sha256 and to_sha256 must be SHA-256 hex digests.",
            ))

        undo = entry.get("undo")
        if not isinstance(undo, Mapping):
            issues.append(_issue(
                CODE_MISSING_UNDO,
                path,
                "Every step requires an explicit inverse undo step.",
            ))
        else:
            undo_path = undo.get("path")
            undo_from = _digest(undo.get("from_sha256"))
            undo_to = _digest(undo.get("to_sha256"))
            if (
                undo_path != path
                or undo_from is None
                or undo_to is None
                or from_digest is None
                or to_digest is None
                or undo_from != to_digest
                or undo_to != from_digest
            ):
                issues.append(_issue(
                    CODE_NON_REVERSIBLE_STEP,
                    path,
                    "Undo must target the same path and exactly reverse both digests.",
                ))

        raw_dependencies = entry.get("dependencies", [])
        dependencies: list[str] = []
        if not isinstance(raw_dependencies, (list, tuple)):
            issues.append(_issue(
                CODE_INVALID_DEPENDENCY,
                path,
                "Dependencies must be a list or tuple of plan paths.",
            ))
        else:
            for dependency in raw_dependencies:
                if not _valid_path(dependency) or dependency in dependencies:
                    issues.append(_issue(
                        CODE_INVALID_DEPENDENCY,
                        path,
                        f"Invalid or duplicate dependency: {dependency!r}.",
                    ))
                    continue
                dependencies.append(dependency)
        steps.append(_Step(path, from_digest, to_digest, tuple(dependencies)))
    return steps, issues


def _dependency_order(steps: list[_Step]) -> tuple[tuple[str, ...], list[RollbackIssue]]:
    issues: list[RollbackIssue] = []
    by_path = {step.path: step for step in steps}
    dependencies: dict[str, set[str]] = {}
    dependents: dict[str, set[str]] = {step.path: set() for step in steps}
    for step in steps:
        known: set[str] = set()
        for dependency in step.dependencies:
            if dependency not in by_path:
                issues.append(_issue(
                    CODE_UNKNOWN_DEPENDENCY,
                    step.path,
                    f"Dependency {dependency!r} has no rollback step.",
                ))
                continue
            known.add(dependency)
            dependents[dependency].add(step.path)
        dependencies[step.path] = known

    indegree = {path: len(required) for path, required in dependencies.items()}
    ready = [path for path, degree in indegree.items() if degree == 0]
    heapq.heapify(ready)
    dependency_first: list[str] = []
    while ready:
        path = heapq.heappop(ready)
        dependency_first.append(path)
        for dependent in sorted(dependents[path]):
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                heapq.heappush(ready, dependent)

    if len(dependency_first) != len(steps):
        cyclic_or_blocked = sorted(path for path, degree in indegree.items() if degree > 0)
        issues.append(_issue(
            CODE_DEPENDENCY_CYCLE,
            "plan.steps.dependencies",
            "Dependency graph contains a cycle: " + ", ".join(cyclic_or_blocked),
        ))
        return (), issues
    if issues:
        return (), issues
    return tuple(reversed(dependency_first)), issues


def guard_rollback(plan: Any, inventory: Any, current_state: Any) -> RollbackDecision:
    """Validate and order a rollback without performing any external effect.

    Every validation failure closes authorization.  The observed current state
    is an in-memory ``{relative_path: sha256}`` mapping.  Extra inventory files
    and unrelated current-state entries are allowed: plans may be deliberately
    scoped to a subset of a release.
    """

    plan_digest = _safe_plan_checksum(plan)
    if not isinstance(plan, Mapping):
        return RollbackDecision(
            BLOCKED,
            (),
            (_issue(CODE_INVALID_PLAN, "plan", "Rollback plan must be a mapping."),),
            None,
        )

    issues: list[RollbackIssue] = []
    if plan_digest is None:
        issues.append(_issue(
            CODE_INVALID_PLAN,
            "plan",
            "Plan must be deterministically JSON serializable without NaN.",
        ))
    plan_id = plan.get("plan_id")
    if not isinstance(plan_id, str) or not plan_id.strip() or plan_id != plan_id.strip():
        issues.append(_issue(
            CODE_INVALID_PLAN,
            "plan.plan_id",
            "A non-empty, trimmed plan_id is required.",
        ))
    if plan.get("reversible") is not True:
        issues.append(_issue(
            CODE_PLAN_NOT_REVERSIBLE,
            "plan.reversible",
            "A rollback plan must explicitly declare reversibility and prove it with undo steps.",
        ))

    inventory_index, inventory_issues = _validate_inventory(inventory)
    issues.extend(inventory_issues)
    declared_inventory = inventory.get("inventory_sha256") if isinstance(inventory, Mapping) else None
    if plan.get("inventory_sha256") != declared_inventory or _digest(declared_inventory) is None:
        issues.append(_issue(
            CODE_INVENTORY_BINDING,
            "plan.inventory_sha256",
            "Plan is not bound to a syntactically valid checksum of the supplied inventory.",
        ))

    steps, step_issues = _parse_steps(plan)
    issues.extend(step_issues)
    order, graph_issues = _dependency_order(steps)
    issues.extend(graph_issues)

    if "rollback_order" in plan and not graph_issues:
        declared_order = plan.get("rollback_order")
        if not isinstance(declared_order, (list, tuple)) or tuple(declared_order) != order:
            issues.append(_issue(
                CODE_ORDER_MISMATCH,
                "plan.rollback_order",
                "Declared order is not the exact reverse topological dependency order.",
            ))

    if not isinstance(current_state, Mapping):
        issues.append(_issue(
            CODE_INVALID_CURRENT_STATE,
            "current_state",
            "Observed current state must be a path-to-SHA-256 mapping.",
        ))
        current_state = {}

    for step in steps:
        if step.from_sha256 is not None:
            if step.path not in current_state:
                issues.append(_issue(
                    CODE_MISSING_CURRENT_STATE,
                    step.path,
                    "No observed current checksum was supplied for this path.",
                ))
            else:
                observed = _digest(current_state.get(step.path))
                if observed is None or observed != step.from_sha256:
                    issues.append(_issue(
                        CODE_CURRENT_MISMATCH,
                        step.path,
                        "Observed current checksum differs from the plan's from_sha256.",
                    ))
        if step.to_sha256 is not None:
            target = inventory_index.get(step.path)
            if target is None:
                issues.append(_issue(
                    CODE_TARGET_MISSING,
                    step.path,
                    "No valid inventory artifact pins the rollback target.",
                ))
            elif target != step.to_sha256:
                issues.append(_issue(
                    CODE_TARGET_MISMATCH,
                    step.path,
                    "Rollback target checksum differs from the bound inventory artifact.",
                ))

    # Stable output is independent of dictionary insertion and set iteration order.
    unique_issues = {(i.code, i.path, i.detail): i for i in issues}
    ordered_issues = tuple(unique_issues[key] for key in sorted(unique_issues))
    status = BLOCKED if ordered_issues else READY
    return RollbackDecision(status, order, ordered_issues, plan_digest)


def apply_configuration_rollback(plan: Any, inventory: Any, current_state: Any) -> RollbackDecision:
    """Final pure gate for a separate executor; this function applies nothing."""

    return guard_rollback(plan, inventory, current_state)


# Descriptive integration aliases; none bypasses any guard.
validate_rollback_plan = guard_rollback
authorize_configuration_rollback = guard_rollback
evaluate_rollback = guard_rollback
apply_rollback = apply_configuration_rollback


__all__ = [
    "BLOCKED",
    "INVENTORY_SCHEMA",
    "READY",
    "RollbackDecision",
    "RollbackIssue",
    "SCHEMA",
    "SOURCE_REFS",
    "apply_configuration_rollback",
    "apply_rollback",
    "authorize_configuration_rollback",
    "canonical_json",
    "evaluate_rollback",
    "guard_rollback",
    "inventory_checksum",
    "sha256_hex",
    "validate_rollback_plan",
]
