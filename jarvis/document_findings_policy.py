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
class Requirements:
    """Frozen directed edges calculated from one controller-owned catalog."""

    edges: tuple[RequiresFinding, ...]

    @classmethod
    def from_catalog(cls, edges, orders, query_terms):
        need(type(edges) is tuple and len(edges) <= 512, "BATCH_DEPENDENCY_SCHEMA")
        seen = set()
        graph = {task_id: set() for task_id in orders}
        for e in edges:
            need(type(e) is RequiresFinding and all(type(i) is str and HEX64.fullmatch(i)
                 for i in (e.source_task_id, e.dependent_task_id)) and type(e.literal) is str,
                 "BATCH_DEPENDENCY_SCHEMA")
            parent, child = orders.get(e.source_task_id), orders.get(e.dependent_task_id)
            need(parent is not None and child is not None and parent.project == child.project
                 and parent.compare_all is True and e.literal in query_terms[parent.task_id],
                 "BATCH_DEPENDENCY_SCOPE")
            need(e not in seen, "BATCH_DEPENDENCY_DUPLICATE")
            graph[child.task_id].add(parent.task_id)
            seen.add(e)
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
        return cls(edges)

    def inputs(self, task_id):
        return tuple(e for e in self.edges if e.dependent_task_id == task_id)

    def required_terms(self, task_id):
        return frozenset(e.literal for e in self.edges if e.source_task_id == task_id)
