#!/usr/bin/env python3
"""Read-only boundary probe for the exact TI08 fixture module."""
import importlib.util
from pathlib import Path

SOURCE_COMMIT = "2e60fe77a2b67d5dc7b495aae8cc15301e893ec5"
SOURCE_BLOB = "5715b61ab2f608c59db0961d247ef4b2e2e47dec"
ROOT = Path(__file__).resolve().parents[4]
SOURCE_PATH = ROOT / "evidence/oracle/m02/ti08-deadline-contract-fixture-20261216/ti08_deadline_contract.py"
_spec = importlib.util.spec_from_file_location("ti08_deadline_contract_source", SOURCE_PATH)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"cannot load pinned TI08 source: {SOURCE_PATH}")
source = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(source)
