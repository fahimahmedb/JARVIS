"""An explicit, immutable dependency contract for synthetic document jobs.

Only a separately selected and independently reviewed literal finding may
enable another synthetic task. This is not a scheduler, an approval grant,
a model instruction, or an inference about independently trusted sources.
"""
from __future__ import annotations

from dataclasses import dataclass

from .document_bundle_fixture import need
from .memory import HEX64


@dataclass(frozen=True)
class RequiresFinding:
    source_task_id: str
    dependent_task_id: str
    literal: str


@dataclass(frozen=True)
class ConditionalPrerequisite:
    """One optional same-project check activated by an enrolled literal test."""
    detector_task_id: str
    detector_literal: str
    source_task_id: str
    source_literal: str
    dependent_task_id: str


@dataclass(frozen=True)
class Requirements:
    """Frozen directed edges calculated from one controller-owned catalog."""

    edges: tuple[RequiresFinding, ...]
    decisions: tuple[ConditionalPrerequisite, ...]

    @classmethod
    def from_catalog(cls, edges, orders, query_terms, decisions=()):
        need(type(edges) is tuple and len(edges) <= 512 and type(decisions) is tuple and len(decisions) <= 32,
             "BATCH_DEPENDENCY_SCHEMA")
        seen = set()
        graph = {task_id: set() for task_id in orders}
        def verify(e):
            need(type(e) is RequiresFinding and all(type(i) is str and HEX64.fullmatch(i)
                 for i in (e.source_task_id, e.dependent_task_id)) and type(e.literal) is str,
                 "BATCH_DEPENDENCY_SCHEMA")
            parent, child = orders.get(e.source_task_id), orders.get(e.dependent_task_id)
            need(parent is not None and child is not None and parent.project == child.project
                 and parent.compare_all is True and e.literal in query_terms[parent.task_id],
                 "BATCH_DEPENDENCY_SCOPE")
            return parent.task_id, child.task_id

        for e in edges:
            upstream, downstream = verify(e)
            need(e not in seen, "BATCH_DEPENDENCY_DUPLICATE")
            graph[downstream].add(upstream)
            seen.add(e)
        optional = set()
        linked = set()
        for rule in decisions:
            need(type(rule) is ConditionalPrerequisite
                 and all(type(i) is str and i in orders for i in
                         (rule.detector_task_id, rule.source_task_id, rule.dependent_task_id))
                 and len({rule.detector_task_id, rule.source_task_id, rule.dependent_task_id}) == 3,
                 "BATCH_CONDITIONAL_SCOPE")
            need(rule.source_task_id not in optional, "BATCH_CONDITIONAL_SCOPE")
            optional.add(rule.source_task_id)
            linked.update((rule.detector_task_id, rule.dependent_task_id))
            # Validate the union of all branches, before a fixture is admitted.
            for e in (RequiresFinding(rule.detector_task_id, rule.source_task_id, rule.detector_literal),
                      RequiresFinding(rule.detector_task_id, rule.dependent_task_id, rule.detector_literal),
                      RequiresFinding(rule.source_task_id, rule.dependent_task_id, rule.source_literal)):
                upstream, downstream = verify(e)
                graph[downstream].add(upstream)
        for e in edges:
            linked.update((e.source_task_id, e.dependent_task_id))
        need(not optional.intersection(linked), "BATCH_CONDITIONAL_SCOPE")
        roots = {i for i, deps in graph.items() if not deps}
        checked = set()
        while roots:
            root = roots.pop()
            checked.add(root)
            for child, deps in graph.items():
                if root in deps:
                    deps.remove(root)
                    if not deps:
                        roots.add(child)
        need(checked == set(graph), "BATCH_DEPENDENCY_CYCLE")
        return cls(edges, decisions)

    def inputs(self, task_id):
        return tuple(e for e in self.edges if e.dependent_task_id == task_id)

    def decision_uses(self, task_id):
        return tuple(r for r in self.decisions if task_id in (r.source_task_id, r.dependent_task_id))

    def required_terms(self, task_id):
        values = {e.literal for e in self.edges if e.source_task_id == task_id}
        for rule in self.decisions:
            if rule.detector_task_id == task_id:
                values.add(rule.detector_literal)
            if rule.source_task_id == task_id:
                values.add(rule.source_literal)
        return frozenset(values)
