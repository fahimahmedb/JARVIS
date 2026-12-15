#!/usr/bin/env python3
"""Read-only reproducer for PR #97's Markdown fenced-code false pass."""
import importlib.util
import re
import sys
from pathlib import Path

candidate_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("tools/check_governance.py")
roles_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("roles/README.md")
spec = importlib.util.spec_from_file_location("candidate_checker", candidate_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
roles_text = roles_path.read_text(encoding="utf-8")
baseline_errors = module.validate_active_roles(roles_text)
if baseline_errors:
    print("FAIL_BASELINE_CURRENT_REGISTRY", baseline_errors)
    raise SystemExit(2)
rows = "\n".join(
    line for line in roles_text.splitlines()
    if re.match(r"^\\|\\s*(?:M\\d{2}|R\\d{2})", line)
)
fenced = (
    "## Exemple archivé, non actif\n\n```markdown\n"
    + rows
    + "\nRotation exacte : "
    + ", ".join(module.ACTIVE_ROTATION)
    + ".\n```\n"
)
errors = module.validate_active_roles(fenced)
if not errors:
    print("FAIL_SCOPE_GOVERNANCE_CHECKER_FENCED_MARKDOWN_FALSE_PASS")
    raise SystemExit(1)
print("PASS_FENCED_NONAUTHORITATIVE_REGISTRY_REJECTED")
