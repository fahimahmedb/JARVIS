"""Scoped tool argument schema boundary quarantine journey (M04)."""
import hashlib, json, os, tempfile, time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Set, Tuple

VALIDATION_OK = "ok"
VALIDATION_REJECTED = "rejected"

@dataclass
class QuarantineReceipt:
    idempotency_key: str
    refusal_hash: str
    tool_name: str
    reason: str
    timestamp: float = field(default_factory=time.time)

def _deep_byte_size(value: Any) -> int:
    if isinstance(value, str):
        return len(value.encode('utf-8'))
    return len(json.dumps(value, default=str).encode())

def _strict_type_match(value: Any, expected: str) -> bool:
    if expected == "bool": return type(value) is bool
    if expected == "int": return type(value) is int
    if expected == "float": return type(value) is float
    if expected == "str": return type(value) is str
    if expected == "list": return isinstance(value, list)
    if expected == "dict": return isinstance(value, dict)
    return False

class ScopedToolSchemaQuarantineJourney:
    def __init__(self, schemas: Dict[str, Dict[str, str]], required_fields: Optional[Dict[str, Set[str]]] = None,
                 max_field_bytes: int = 4096, executor: Optional[Callable[[str, Dict], Any]] = None,
                 persistence_dir: Optional[str] = None):
        self._schemas = schemas
        self._required_fields = required_fields or {}
        self._max_field_bytes = max_field_bytes
        self._executor = executor
        if persistence_dir is not None:
            self._dir = persistence_dir
            os.makedirs(self._dir, exist_ok=True)
        else:
            self._dir = tempfile.mkdtemp(prefix="quarantine_m04_")
        self._quarantine: Dict[Tuple[str, str], QuarantineReceipt] = {}
        self._success: Dict[Tuple[str, str], QuarantineReceipt] = {}
        self._tool_executor_calls: list = []
        self._load_persisted()

    @property
    def persistence_dir(self) -> str:
        return self._dir

    def _path(self, scoped_key: Tuple[str, str]) -> str:
        h = hashlib.sha256(f"{scoped_key[0]}:{scoped_key[1]}".encode()).hexdigest()[:16]
        return os.path.join(self._dir, f"{h}.json")

    def _persist(self, scoped_key: Tuple[str, str], receipt: QuarantineReceipt):
        with open(self._path(scoped_key), "w") as f:
            json.dump({"ik": receipt.idempotency_key, "rh": receipt.refusal_hash,
                       "tn": receipt.tool_name, "rs": receipt.reason, "ts": receipt.timestamp}, f)

    def _load_persisted(self):
        for fn in os.listdir(self._dir):
            if not fn.endswith(".json"): continue
            try:
                with open(os.path.join(self._dir, fn)) as f:
                    d = json.load(f)
                r = QuarantineReceipt(d["ik"], d["rh"], d["tn"], d["rs"], d["ts"])
                key = (r.tool_name, r.idempotency_key)
                if r.reason == VALIDATION_OK: self._success[key] = r
                else: self._quarantine[key] = r
            except Exception: pass

    def _compute_hash(self, tool_name: str, payload: Any, key: str) -> str:
        return hashlib.sha256(json.dumps({"t": tool_name, "p": payload, "k": key}, sort_keys=True, default=str).encode()).hexdigest()

    def _validate(self, tool_name: str, args: Any) -> Tuple[str, str]:
        if not isinstance(args, dict):
            return VALIDATION_REJECTED, "args_not_dict"
        if tool_name not in self._schemas: return VALIDATION_REJECTED, "unknown_tool"
        schema = self._schemas[tool_name]
        missing = self._required_fields.get(tool_name, set()) - set(args.keys())
        if missing: return VALIDATION_REJECTED, f"missing_required:{','.join(sorted(missing))}"
        for k, v in args.items():
            if k not in schema: return VALIDATION_REJECTED, f"unknown_field:{k}"
            if not _strict_type_match(v, schema[k]): return VALIDATION_REJECTED, f"type_mismatch:{k}"
            if _deep_byte_size(v) > self._max_field_bytes: return VALIDATION_REJECTED, f"oversized:{k}"
        return VALIDATION_OK, VALIDATION_OK

    def execute(self, tool_name: str, args: Any, idempotency_key: str) -> QuarantineReceipt:
        scoped = (tool_name, idempotency_key)
        rh = self._compute_hash(tool_name, args, idempotency_key)
        for store in (self._quarantine, self._success):
            if scoped in store:
                ex = store[scoped]
                if ex.refusal_hash != rh:
                    return QuarantineReceipt(idempotency_key, ex.refusal_hash, tool_name, "idempotency_conflict")
                return ex
        state, reason = self._validate(tool_name, args)
        receipt = QuarantineReceipt(idempotency_key, rh, tool_name, reason)
        if state == VALIDATION_REJECTED:
            self._quarantine[scoped] = receipt
            self._persist(scoped, receipt)
            return receipt
        if self._executor:
            result = self._executor(tool_name, args)
            self._tool_executor_calls.append((tool_name, args, result))
        else:
            self._tool_executor_calls.append((tool_name, args, None))
        self._success[scoped] = receipt
        self._persist(scoped, receipt)
        return receipt

    def handle_tool_call(self, call: Dict[str, Any]) -> QuarantineReceipt:
        tn = call.get("name", "")
        args = call.get("arguments", {})
        key = call.get("idempotency_key") or hashlib.sha256(json.dumps(call, sort_keys=True, default=str).encode()).hexdigest()
        return self.execute(tn, args, key)

    @property
    def quarantine_store(self): return {f"{t}:{k}": v for (t, k), v in self._quarantine.items()}
    @property
    def success_store(self): return {f"{t}:{k}": v for (t, k), v in self._success.items()}
    @property
    def tool_executor_calls(self): return list(self._tool_executor_calls)
