"""Bounded, single-owner autonomous pass over disjoint synthetic Git jobs.

No new queue, scheduler, model or runtime. This coordinator hands every
admission to Supervisor and consumes only its existing profiled cycle. An
incomplete handoff never buys a retry. The in-memory batch is not a trusted
checkpoint; only Store retains effects. Never pass real task repositories.
"""
from __future__ import annotations

from dataclasses import replace

import sqlite3
import threading

from .core import Store, Refusal, canonical, digest
from .m06_review import ANCHOR
from .document_bundle_fixture import current, need, verify_description
from .document_findings_policy import Requirements
from .document_observation_budget import ObservationBudget, plan_fixture_observations
from .document_service import FixtureMission, fixture_order_queue_sha, read_fixture_receipt, verify_local_archive
from .memory import GitMemory, HEX64
from .model import DeterministicBackend, strict_json
from .supervisor import Supervisor, task_id


BATCH_ARCHIVE_FIELDS = ANCHOR + ("archive_sha256", "review_sha256")


class FixtureBatch:
    """Controller-owned; no queues reconstructed from a snapshot or retry loop."""

    def __init__(self, supervisor, orders, *, requirements=(), observation_budget=None,
                 conditional_prerequisites=()):
        need(type(supervisor) is Supervisor and type(supervisor.backend) is DeterministicBackend
             and type(supervisor.store) is Store and supervisor.store._created_here
             and all(type(m) is GitMemory for m in supervisor.memories), "BATCH_FIXTURE_ONLY")
        self._thread = threading.get_ident()
        self._sup = supervisor
        self._db = supervisor.store
        self._db._scope_file_guard()
        state = self._db.status()
        need(not state["tasks"] and not state["receipts"] and not state["global_stop"],
             "BATCH_FRESH_QUEUE_REQUIRED")
        need(observation_budget is None or type(observation_budget) is ObservationBudget,
             "BATCH_OBSERVATION_BUDGET")
        self._budget = observation_budget
        self._reserved_plans = {}
        self._charged = {}
        self._catalog = tuple(supervisor.memories)
        self._projects = tuple(m.project for m in self._catalog)
        need(type(orders) is tuple and 1 <= len(orders) <= 200
             and all(type(o) is FixtureMission and o.project in self._projects
                     and type(o.task_id) is str and o.observation_allowance is None
                     and o.require_queued is False for o in orders), "BATCH_ORDERS")
        self._orders = {o.task_id: o for o in orders}
        need(len(self._orders) == len(orders), "BATCH_DUPLICATE_ORDER")
        # Read sets stay disjoint, even for an explicit result dependency.
        self._snapshots = {}
        roots = set()
        query_terms = {}
        for memory in self._catalog:
            snap = memory.snapshot()
            self._snapshots[memory.project] = snap
            claimed_paths = set()
            for source in snap.tasks:
                ident = task_id(memory.project, source.spec)
                order = self._orders.get(ident)
                need(order is not None and order.project == memory.project
                     and source.spec["capability"] == "local", "BATCH_CATALOG_MISMATCH")
                auth = current(order.resolve, order.project, ident)
                env, grant, specs = verify_description(auth, project=order.project, task_id=ident)
                paths = {spec.path for spec in specs}
                need(order.request_digest == digest(auth.request)
                     and order.envelope_sha256 == digest(auth.envelope)
                     and order.objective_version == env["objective_version"]
                     and grant.commit == snap.commit and order.selected_path in paths
                     and any(spec.path == source.spec["name"] and source.blob == spec.blob_oid
                             and source.spec["source_sha"] == spec.sha256 for spec in specs),
                     "BATCH_STALE_ORDER")
                need(not paths.intersection(claimed_paths), "BATCH_DEPENDENCY_UNRESOLVED")
                claimed_paths.update(paths)
                roots.add(ident)
                query_terms[ident] = frozenset(q for spec in specs for q in spec.queries)
                if self._budget is not None:
                    self._reserved_plans[ident] = plan_fixture_observations(memory, auth=auth, order=order,
                                                                          grant=grant, specs=specs)
        need(roots == set(self._orders), "BATCH_CATALOG_MISMATCH")
        self._requirements = Requirements.from_catalog(requirements, self._orders, query_terms,
                                                      decisions=conditional_prerequisites)
        self._finding_proofs = {}
        self._ledger = {}
        self._acknowledged = {}
        self._halted = False
        self._running = False

    def _checkpoint(self):
        self._db._scope_file_guard()
        need(self._db._created_here and self._sup.store is self._db
             and tuple(self._sup.memories) == self._catalog
             and tuple(m.project for m in self._catalog) == self._projects
             and type(self._sup.backend) is DeterministicBackend, "BATCH_BINDING_LOST")
        state = self._db.status()
        rows = {r["id"]: r for r in state["tasks"]}
        # This batch has exclusive use of a fresh fixture. A concurrent claim,
        # missing receipt or unexplained imported row is a reconciliation gate.
        need(set(rows) == set(self._ledger), "BATCH_STATE_DIVERGED")
        for ident, (prior, anchor) in self._ledger.items():
            need(prior == rows[ident], "BATCH_STATE_DIVERGED")
            if anchor:
                read_fixture_receipt(self._db, ident, expected_anchor=anchor)
        return state

    def _last_global_stop(self):
        for row in self._db.db.execute("SELECT seq,detail FROM events WHERE kind='STOP' ORDER BY seq DESC"):
            if strict_json(row["detail"])["project"] is None:
                return row["seq"]
        return 0

    def _consume(self, order, state):
        # Recheck dependencies at the normal authority boundary, including the
        # consumer and final local transaction. Not a second rights system.
        if self._requirements.inputs(order.task_id) or self._requirements.decision_uses(order.task_id):
            base_order = order

            def resolve_order(project, task_id):
                need((project, task_id) == (base_order.project, base_order.task_id), "BATCH_DEPENDENCY_SCOPE")
                need(self._blocked_by_dependency(task_id) is None, "BATCH_DEPENDENCY_WITHHELD")
                return current(base_order.resolve, project, task_id)

            order = replace(order, resolve=resolve_order)

        allowance = self._reserved_plans.get(order.task_id)
        if allowance is not None:
            order = replace(order, observation_allowance=allowance)
        order = replace(order, require_queued=True)
        result = self._sup.cycle(fixture_mission=order)
        outcome = result["execution"]
        detail = result["document_observation"]
        rows = [r for r in self._db.status()["tasks"] if r["id"] == order.task_id]
        need(len(rows) == 1 and rows[0]["attempts"] == 1 and rows[0]["project"] == order.project
             and outcome["task_id"] == rows[0]["id"] and rows[0]["reason"] == outcome["reason"]
             and rows[0]["status"] in {"BLOCK", "DONE_VERIFIED"}, "BATCH_ACK_REQUIRED")
        row = rows[0]
        record = {"project": order.project, "task_id": order.task_id, "priority": row["priority"],
                  "previous_turn": next((p["last_served"] for p in state["projects"]
                                         if p["id"] == order.project), 0),
                  "status": row["status"], "reason": row["reason"], "observation": detail["status"]}
        anchor = None
        decisions = None
        if row["status"] == "BLOCK":
            need(outcome["status"] in {"BLOCK", "STOP"}
                 and not {"brief", "brief_html", "consultation"}.intersection(result), "BATCH_ACK_REQUIRED")
            record["stage"] = detail.get("stage")
        else:
            need(outcome["status"] == "DONE_VERIFIED"
                 and detail["status"] == "DEV_REVIEWED_PREVIEW_RENDERED"
                 and detail["request_digest"] == order.request_digest
                 and detail["task_id"] == order.task_id and detail["project"] == order.project
                 and detail["authority_granted"] is False
                 and detail["live_mission_finish"] == "NOT_EXECUTED", "BATCH_ACK_REQUIRED")
            # Consume and hash the actual response. Do not carry private views,
            # terms or excerpts beyond the call or into the next project.
            anchor = detail["archive_sha256"]
            proof = read_fixture_receipt(self._db, order.task_id, expected_anchor=anchor)
            need(proof["attempt_id"] == detail["attempt_id"]
                 and proof["html_sha256"] == digest(result["consultation"].encode())
                 and proof["review_sha256"] == detail["review_sha256"], "BATCH_RESULT_DRIFT")
            observed = {k: detail[k] for k in BATCH_ARCHIVE_FIELDS}
            need(observed["objective_version"] == order.objective_version
                 and observed["generation"] == row["generation"]
                 and observed["owner"] == "supervisor-worker", "BATCH_ACK_WRONG_ATTEMPT")
            self._check_archive_subject(order.task_id, observed)
            record.update(attempt_id=proof["attempt_id"], review_sha256=proof["review_sha256"],
                          archive_sha256=anchor, observations=detail["observations"],
                          cited_paths=detail["cited_paths"])
            if order.compare_all:
                need(digest(canonical(result["brief"]).encode()) == detail["brief_sha256"]
                     and digest(result["brief_html"].encode()) == detail["brief_html_sha256"],
                     "BATCH_RESULT_DRIFT")
                hits = [f["verdict"] for f in result["brief"]["findings"]]
                need(hits and all(v in {"MET", "BELOW", "UNKNOWN"} for v in hits), "BATCH_RESULT_DRIFT")
                record["findings"] = {key: hits.count(key) for key in ("MET", "BELOW", "UNKNOWN")}
                terms = self._requirements.required_terms(order.task_id)
                if terms:
                    brief = result["brief"]
                    rendered = self._db.db.execute(
                        "SELECT detail FROM events WHERE task_id=? AND kind='D04_FIXTURE_RENDERED'",
                        (order.task_id,)).fetchall()
                    need(len(rendered) == 1 and strict_json(rendered[0]["detail"])["brief_sha256"]
                         == detail["brief_sha256"], "BATCH_FINDING_DRIFT")
                    need(canonical({k: brief[k] for k in ("project", "task_id", "request_digest",
                                                         "review_sha256", "attempt_id", "objective_version")})
                         == canonical({k: observed[k] for k in ("project", "task_id", "request_digest",
                                                             "review_sha256", "attempt_id", "objective_version")}),
                         "BATCH_FINDING_DRIFT")
                    marks = [(entry["query"], entry["verdict"]) for entry in brief["findings"]
                             if entry["query"] in terms]
                    need(len(marks) == len(terms) and len({q for q, _ in marks}) == len(terms),
                         "BATCH_FINDING_DRIFT")
                    decisions = tuple(marks)
        self._ledger[order.task_id] = (row, anchor)
        if anchor is not None:
            self._acknowledged[order.task_id] = canonical(observed)
        if decisions is not None:
            self._finding_proofs[order.task_id] = decisions
        if allowance is not None:
            need(anchor is None or detail["observations"] == allowance.planned, "BATCH_OBSERVATION_ACCOUNTING")
            record["observations_charged"] = allowance.planned
        return record

    def _check_archive_subject(self, task_id, anchor):
        reviews = self._db.db.execute(
            "SELECT seq,detail FROM events WHERE task_id=? AND kind='D04_FIXTURE_REVIEWED'", (task_id,)
        ).fetchall()
        need(len(reviews) == 1, "BATCH_ACK_LINEAGE")
        review = strict_json(reviews[0]["detail"])
        need(canonical(review["expected"]) == canonical({k: anchor[k] for k in ANCHOR})
             and review["review_sha256"] == anchor["review_sha256"], "BATCH_ACK_LINEAGE")
        return reviews[0]["seq"]

    def _recheck_dependency_source(self, task_id):
        # May run in the finalizer's existing writer transaction: do not
        # start your own BEGIN or consume a second observer/lease.
        order = self._orders[task_id]
        self._db._scope_file_guard()
        expected = strict_json(self._acknowledged[task_id])
        try:
            auth = current(order.resolve, order.project, task_id)
        except Refusal:
            return False
        if digest(auth.request) != order.request_digest or digest(auth.envelope) != order.envelope_sha256:
            return False
        receipt = verify_local_archive(self._db, task_id)
        need(all(receipt[k] == expected[k] for k in ("archive_sha256", "attempt_id", "review_sha256")),
             "BATCH_FINDING_DRIFT")
        seq = self._check_archive_subject(task_id, expected)
        for record in self._db.db.execute("SELECT detail FROM events WHERE kind='STOP' AND seq>?", (seq,)):
            if strict_json(record[0])["project"] in (None, order.project):
                return False
        return True

    def _finding_state(self, source, literal, checked):
        if source not in self._ledger:
            return "NOT_REVIEWED"
        if source not in self._finding_proofs:
            return "HAS_NO_RESULT"
        if source not in checked:
            if not self._recheck_dependency_source(source) or self._blocked_by_dependency(source, checked):
                return "STALE"
            checked.add(source)
        return dict(self._finding_proofs[source])[literal]

    def _blocked_by_dependency(self, task_id, checked=None):
        checked = set() if checked is None else checked
        for edge in self._requirements.inputs(task_id):
            condition = self._finding_state(edge.source_task_id, edge.literal, checked)
            if condition != "MET":
                return "PREREQUISITE_" + condition
        for rule in self._requirements.decision_uses(task_id):
            discovery = self._finding_state(rule.detector_task_id, rule.detector_literal, checked)
            if discovery == "BELOW":
                # Only a current reviewed result ruling out the threshold may omit the
                # explicitly optional operation, never UNKNOWN or a failure.
                if task_id == rule.source_task_id:
                    return "DISCOVERY_NOT_REQUIRED"
            elif discovery == "MET":
                if task_id == rule.dependent_task_id:
                    evidence = self._finding_state(rule.source_task_id, rule.source_literal, checked)
                    if evidence != "MET":
                        return "PREREQUISITE_" + evidence
            else:
                return "DISCOVERY_" + discovery
        return None

    def retain_archive_anchor(self, *, project, task_id, expected_archive_sha256):
        """One successful acknowledgement, delivered to its original controller.

        Not part of advance()'s response and not derived from a backup. This
        method issues no read permission or repeatable capability. It does
        not run the M06 copy review, and custody is the caller's responsibility.
        """
        try:
            need(self._thread == threading.get_ident() and not self._running and not self._halted
                 and self._db._created_here and self._sup.store is self._db
                 and type(task_id) is str and type(project) is str
                 and type(expected_archive_sha256) is str and HEX64.fullmatch(expected_archive_sha256),
                 "BATCH_ARCHIVE_UNAVAILABLE")
            order = self._orders.get(task_id)
            raw = self._acknowledged.get(task_id)
            need(order is not None and order.project == project and raw is not None, "BATCH_ARCHIVE_UNAVAILABLE")
            anchor = strict_json(raw)
            need(anchor["archive_sha256"] == expected_archive_sha256, "BATCH_ARCHIVE_UNAVAILABLE")
            memory = next(m for m in self._catalog if m.project == project)
            db = self._db.db
            self._db._scope_file_guard()
            need(not db.in_transaction, "BATCH_ARCHIVE_UNAVAILABLE")

            def observation():
                self._db._scope_file_guard()
                auth = current(order.resolve, project, task_id)
                memory.assert_current(self._snapshots[project])
                guard = db.execute("""SELECT p.stopped,c.stopped FROM projects AS p
                    CROSS JOIN control AS c WHERE p.id=? AND c.id=1""", (project,)).fetchone()
                need(guard is not None and tuple(guard) == (0, 0)
                     and digest(auth.request) == order.request_digest
                     and digest(auth.envelope) == order.envelope_sha256, "BATCH_ARCHIVE_UNAVAILABLE")
                return db.total_changes, db.execute("PRAGMA data_version").fetchone()[0]

            before = observation()
            proof = read_fixture_receipt(self._db, task_id, expected_anchor=expected_archive_sha256)
            need(proof["attempt_id"] == anchor["attempt_id"]
                 and proof["review_sha256"] == anchor["review_sha256"], "BATCH_ARCHIVE_UNAVAILABLE")
            seq = self._check_archive_subject(task_id, anchor)
            for record in db.execute("SELECT detail FROM events WHERE kind='STOP' AND seq>?", (seq,)):
                need(strict_json(record[0])["project"] not in (None, project), "BATCH_ARCHIVE_UNAVAILABLE")
            need(observation() == before and not db.in_transaction, "BATCH_ARCHIVE_UNAVAILABLE")
            return anchor
        except (ValueError, TypeError, KeyError, AttributeError, OSError, StopIteration, RuntimeError, sqlite3.Error):
            raise Refusal("BATCH_ARCHIVE_UNAVAILABLE") from None

    def advance(self, *, limit=None):
        """Continue until exhausted, explicitly yielded, STOP or a safety gate.

        No implicit restart after a STOP, a lost return, preflight refusal or
        external write. A later *explicit* call may cross a released STOP but
        cannot repeat an earlier attempt. No scheduler or timer is installed.
        """
        need(self._thread == threading.get_ident() and not self._running, "BATCH_OWNER_ONLY")
        need(not self._halted, "BATCH_RECONCILIATION_REQUIRED")
        need(limit is None or (type(limit) is int and 1 <= limit <= len(self._orders)),
             "BATCH_INVALID_BUDGET")
        self._running = True
        try:
            return self._run(len(self._orders) if limit is None else limit)
        except BaseException:
            self._halted = True
            raise
        finally:
            self._running = False

    def _run(self, limit):
        records = []
        initial_stop = self._last_global_stop()
        while True:
            state = self._checkpoint()
            paused = {p["id"] for p in state["projects"] if p["stopped"]}
            remaining = set(self._orders) - set(self._ledger)
            active = {i for i in remaining if self._orders[i].project not in paused}
            stopped = state["global_stop"] or initial_stop != self._last_global_stop()
            withheld = {}
            if not stopped:
                for ident in sorted(active):
                    reason = self._blocked_by_dependency(ident)
                    if reason is not None:
                        withheld[ident] = reason
            skipped = sorted(i for i, v in withheld.items() if v == "DISCOVERY_NOT_REQUIRED")
            policy_eligible = active - set(withheld)
            budgets = {}
            if self._budget is not None and not stopped:
                left = self._budget.usable - sum(self._charged.values())
                need(left >= 0, "BATCH_OBSERVATION_ACCOUNTING")
                budgets = {i: self._reserved_plans[i].planned for i in sorted(policy_eligible)
                           if self._reserved_plans[i].planned > left}
            eligible = policy_eligible - set(budgets)
            if stopped:
                boundary = "STOP"
            elif not remaining:
                boundary = "NO_REMAINING_FIXTURE_ORDER"
            elif not eligible:
                boundary = ("OBSERVATION_LIMIT" if budgets else
                            "NO_REQUIRED_FIXTURE_WORK" if remaining == set(skipped) else
                            "DEPENDENCY_NOT_MET" if active - set(skipped) else "PROJECTS_STOPPED")
            elif len(records) >= limit:
                boundary = "YIELD"
            else:
                for memory in self._catalog:
                    if memory.project not in paused:
                        memory.assert_current(self._snapshots[memory.project])
                # If an order has already been withdrawn, the planner must
                # not leave its root in PENDING for a different worker. Check
                # all eligible orders, not a second copy of deterministic rank.
                # This is not atomic with external changes: the cycle also
                # checks the chosen order after admission and through effect.
                for ident in sorted(eligible):
                    order = self._orders[ident]
                    auth = current(order.resolve, order.project, ident)
                    need(digest(auth.request) == order.request_digest
                         and digest(auth.envelope) == order.envelope_sha256, "BATCH_STALE_ORDER")
                if initial_stop != self._last_global_stop():
                    raise Refusal("BATCH_STOP_DURING_ADMISSION")
                # Keep the existing planner's project fairness and deterministic
                # priority choice. Never override Store.claim or pick a substitute.
                filters = {"_fixture_eligible": frozenset(eligible),
                           "_fixture_reservations": {i: fixture_order_queue_sha(self._orders[i])
                                                     for i in sorted(eligible)}}
                admission = self._sup.admit_next(_allowed_projects=self._projects, _available=("local",), **filters)
                need(admission["status"] == "ADMITTED" and admission["task_id"] in eligible,
                     "BATCH_ADMISSION_CHANGED")
                if initial_stop != self._last_global_stop():
                    raise Refusal("BATCH_STOP_DURING_ADMISSION")
                selected = admission["task_id"]
                if self._budget is not None:
                    allowance = self._reserved_plans[selected].planned
                    need(selected not in self._charged and allowance <= left, "BATCH_OBSERVATION_ACCOUNTING")
                    # No refund after uncertain effects, even with no caller result.
                    self._charged[selected] = allowance
                records.append(self._consume(self._orders[selected], state))
                continue
            budget_report = {}
            if self._budget is not None:
                spent = sum(self._charged.values())
                budget_report = {"observation_budget": dict(unit="LOCAL_M04_OBSERVATION",
                    total=self._budget.total, reserved=self._budget.reserved, charged=spent,
                    available=self._budget.usable-spent, withheld=budgets)}
            return dict(boundary=boundary, steps=records, unattempted=len(remaining),
                        withheld_by_dependency={i: v for i, v in withheld.items() if i not in skipped},
                        skipped_by_condition=skipped,
                        blocked=sorted(i for i, (row, _) in self._ledger.items() if row["status"] == "BLOCK"),
                        consumed=sum(1 for _, anchor in self._ledger.values() if anchor),
                        authority_granted=False, live_mission_finish="NOT_EXECUTED", **budget_report)
