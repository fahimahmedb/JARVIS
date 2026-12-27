"""M03 zero-AI ops + doc pipeline integrated with tool broker and cost guard."""
from __future__ import annotations
import dataclasses
import hashlib
import json
import time
from typing import Dict, List, Optional


@dataclasses.dataclass
class AuditRecord:
    tool: str
    status: str
    cost_usd: float
    ts: float
    caller: str

    def redacted(self) -> str:
        return json.dumps({"tool": self.tool, "status": self.status,
                           "cost_usd": self.cost_usd, "caller": self.caller})


@dataclasses.dataclass
class CostBudget:
    max_usd: float
    spent_usd: float = 0.0

    def remaining(self) -> float:
        return max(0.0, self.max_usd - self.spent_usd)

    def charge(self, amount: float) -> bool:
        if amount < 0:
            raise ValueError("cost must be non-negative")
        if self.spent_usd + amount > self.max_usd:
            return False
        self.spent_usd += amount
        return True

    def is_exhausted(self) -> bool:
        return self.remaining() <= 0.0


class BrokerDenial(Exception):
    pass


class CostCapBreach(Exception):
    pass


class ToolBroker:
    def __init__(self, budget: CostBudget):
        self._budget = budget
        self._audit: List[AuditRecord] = []
        self._denied_tools: set = set()

    def deny_tool(self, tool: str) -> None:
        self._denied_tools.add(tool)

    def request(self, tool: str, cost_usd: float, caller: str = "unknown") -> AuditRecord:
        if tool in self._denied_tools:
            rec = AuditRecord(tool, "denied", 0.0, time.time(), caller)
            self._audit.append(rec)
            raise BrokerDenial(f"tool {tool!r} denied by broker")
        if self._budget.is_exhausted():
            rec = AuditRecord(tool, "cost_cap", 0.0, time.time(), caller)
            self._audit.append(rec)
            raise CostCapBreach(f"budget exhausted; cannot fund {tool!r}")
        if not self._budget.charge(cost_usd):
            rec = AuditRecord(tool, "cost_cap", cost_usd, time.time(), caller)
            self._audit.append(rec)
            raise CostCapBreach(f"charge {cost_usd} exceeds remaining budget")
        rec = AuditRecord(tool, "granted", cost_usd, time.time(), caller)
        self._audit.append(rec)
        return rec

    @property
    def audit(self) -> List[AuditRecord]:
        return list(self._audit)

    @property
    def budget(self) -> CostBudget:
        return self._budget


class ZeroAIOps:
    def __init__(self, broker: ToolBroker):
        self._broker = broker
        self._logs: List[str] = []

    def run_ops(self, tools: List[str]) -> List[str]:
        results = []
        for tool in tools:
            try:
                rec = self._broker.request(tool, cost_usd=0.01, caller="zero_ai_ops")
                results.append(f"{tool}:ok")
                self._logs.append(rec.redacted())
            except (BrokerDenial, CostCapBreach) as exc:
                self._logs.append(f"ops_halt: {exc}")
                break
        return results

    @property
    def logs(self) -> List[str]:
        return list(self._logs)


class DocPipeline:
    def __init__(self, broker: ToolBroker):
        self._broker = broker
        self._logs: List[str] = []

    def generate(self, doc_name: str) -> str:
        try:
            rec = self._broker.request("doc_gen", cost_usd=0.02, caller="doc_pipeline")
            content = hashlib.sha256(doc_name.encode()).hexdigest()[:16]
            self._logs.append(rec.redacted())
            return content
        except (BrokerDenial, CostCapBreach) as exc:
            self._logs.append(f"doc_halt: {exc}")
            return ""

    @property
    def logs(self) -> List[str]:
        return list(self._logs)


def integrate(tools: List[str], doc_name: str, budget_max: float,
              denied: Optional[set] = None) -> Dict[str, object]:
    budget = CostBudget(max_usd=budget_max)
    broker = ToolBroker(budget)
    if denied:
        for t in denied:
            broker.deny_tool(t)
    ops = ZeroAIOps(broker)
    doc = DocPipeline(broker)
    ops_results = ops.run_ops(tools)
    doc_output = doc.generate(doc_name)
    return {
        "ops_results": ops_results,
        "doc_output": doc_output,
        "audit": [r.redacted() for r in broker.audit],
        "budget_spent": broker.budget.spent_usd,
        "logs": ops.logs + doc.logs,
    }
