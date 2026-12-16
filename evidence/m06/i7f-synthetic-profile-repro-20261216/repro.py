#!/usr/bin/env python3
"""Fresh source-derived M06 I7.f reproducer. Synthetic profile only; no full Hermes import."""
import fnmatch, json, os, re, sys, tempfile, types, unicodedata, unittest
from pathlib import Path
from typing import Any, Optional

print(f"PYTHON={sys.version.split()[0]}")
print(f"PLATFORM={sys.platform}")
print(f"EUID={os.geteuid()}")
print("SCOPE=SOURCE_SLICED_SYNTHETIC_PROFILE_ONLY")

CONFIG, CONFIG_ERROR = {}, False
hermes_cli = types.ModuleType("hermes_cli"); hermes_cli.__path__ = []
config_mod = types.ModuleType("hermes_cli.config")
def load_config():
    if CONFIG_ERROR: raise OSError("synthetic config read failure")
    return CONFIG
def cfg_get(cfg, *keys, default=None):
    value = cfg
    for key in keys:
        if not isinstance(value, dict) or key not in value: return default
        value = value[key]
    return value
config_mod.load_config, config_mod.cfg_get = load_config, cfg_get
sys.modules["hermes_cli"], sys.modules["hermes_cli.config"] = hermes_cli, config_mod

# approval/write_approval.py:47-62
_SUBSYSTEMS = ("memory", "skills")
CONFIG_KEY = "write_approval"
_TRUTHY_STRINGS = frozenset({"on", "true", "yes", "1", "approve", "enabled"})
def write_approval_enabled(subsystem: str) -> bool:
    if subsystem not in _SUBSYSTEMS: return False
    try:
        from hermes_cli.config import load_config, cfg_get
        return _normalize_enabled(cfg_get(load_config(), subsystem, CONFIG_KEY, default=False))
    except Exception: return False
def _normalize_enabled(value: Any) -> bool:
    if isinstance(value, bool): return value
    return isinstance(value, str) and value.strip().lower() in _TRUTHY_STRINGS

# file_tools_write_guards.py:181-254
_PROTECTED_INSTRUCTION_BASENAMES = frozenset({"agents.md", "claude.md", "soul.md", ".cursorrules"})
def _name_key(name: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())
def _expand_tilde(filepath: str, task_id: str) -> str: return os.path.expanduser(filepath)
def _resolve_path_for_task(filepath: str, task_id: str) -> Path: return Path(os.path.abspath(filepath))
def _hermes_exempt_homes() -> tuple[str, ...]: return ()
def deny_key(value: str) -> str: return os.path.normcase(os.path.normpath(value))
terminal_backends = types.ModuleType("terminal_backends"); terminal_backends.__path__ = []
hosted_scope_mod = types.ModuleType("terminal_backends.hosted_scope")
hosted_scope_mod.hosted_scope = lambda: None
hosted_scope_mod.sandbox_lexical_path = lambda path: None
sys.modules["terminal_backends"], sys.modules["terminal_backends.hosted_scope"] = terminal_backends, hosted_scope_mod
def _protected_instruction_config() -> tuple[bool, list[str]]:
    try:
        from hermes_cli.config import load_config, cfg_get
        cfg = load_config()
        enabled = cfg_get(cfg, "security", "protected_instruction_files", default=True)
        extra = cfg_get(cfg, "security", "protected_instruction_extra_patterns", default=[])
    except Exception: return True, []
    if not isinstance(enabled, bool): enabled = True
    if not isinstance(extra, list): extra = []
    return enabled, [str(p) for p in extra if p]
def _protected_instruction_reason(filepath: str, task_id: str = "default", *, enabled: bool | None = None, extra_patterns: list[str] | None = None) -> str | None:
    if enabled is None or extra_patterns is None: enabled, extra_patterns = _protected_instruction_config()
    if not enabled: return None
    from terminal_backends.hosted_scope import hosted_scope, sandbox_lexical_path
    hosted = hosted_scope() is not None
    try: normalized = os.path.normpath(_expand_tilde(filepath, task_id))
    except ValueError:
        if not hosted: raise
        normalized = os.path.normpath(filepath)
    try:
        anchored = str(_resolve_path_for_task(filepath, task_id))
        lexical = sandbox_lexical_path(anchored)
        resolved = lexical if lexical is not None else os.path.realpath(anchored)
    except (OSError, ValueError, RuntimeError):
        resolved = normalized if hosted else os.path.realpath(normalized)
    for candidate in (normalized, resolved):
        base = os.path.basename(candidate)
        keys = (base.lower(), _name_key(base))
        if keys[1] in _PROTECTED_INSTRUCTION_BASENAMES or any(fnmatch.fnmatch(key, norm(pattern)) for pattern in extra_patterns for key, norm in zip(keys, (str.lower, _name_key))): return base
    for real_home in _hermes_exempt_homes():
        if resolved == real_home or resolved.startswith(real_home + os.sep): return None
    for candidate in (normalized, resolved):
        parts = candidate.replace("\\", "/").rstrip("/").split("/")
        if len(parts) >= 2 and deny_key(parts[-2]) == ".hermes": return candidate
    return None

# skill_lock.py:39-55 and 407-429
_WRITEISH_CODE = re.compile(
    r"open\s*\([^)]*['\"][rbt]*[wax+][^'\"]*['\"]|\.write(?:_text|_bytes|lines)?\s*\(|"
    r"\b(?:unlink|rmtree|removedirs|remove|rmdir|rename|truncate|chmod|chown|mkdir|makedirs|symlink|"
    r"copyfile|copytree|copy2?|move|touch)\s*\(|\bos\.replace\s*\(|\.replace\s*\(\s*(?:Path|['\"]/)|"
    r"(?:write|append)File(?:Sync)?|(?:rm|unlink|rename|mkdir|copyFile|cp)Sync|"
    r"(?:^|[\s;|&])>{1,2}|\bsed\s+-i|\b(?:mv|rm|cp|tee|touch)\s", re.IGNORECASE)
CURRENT_PROFILE = "/tmp/synthetic-profile-placeholder"
class _UsageForLock:
    def _skills_dir(self): return str(Path(CURRENT_PROFILE) / "skills")
def _skill_usage(): return _UsageForLock()
def _inside(path: str, root: str) -> bool: return path == root or path.startswith(root.rstrip(os.sep) + os.sep)
def _hit(path: str, locked, record): return None
def skill_refusal(name: str): return f"Skill '{name}' is locked by the user, so the agent cannot change it."
RECORD_REFUSAL = "skills/.usage.json holds the user's skill locks."
hermes_constants = types.ModuleType("hermes_constants")
hermes_constants.get_hermes_home = lambda: Path(CURRENT_PROFILE)
sys.modules["hermes_constants"] = hermes_constants
def _code_refusal(code: str, locked, record, cwd: str = "") -> str | None:
    from hermes_constants import get_hermes_home
    if not _WRITEISH_CODE.search(code): return None
    if cwd and (reason := _hit(cwd, locked, record)): return reason
    home, hermes_home = os.path.expanduser("~"), str(get_hermes_home())
    text = code.replace("$HERMES_HOME", hermes_home).replace("~", home)
    skills_root = os.path.realpath(_skill_usage()._skills_dir())
    if ".usage.json" in text: return RECORD_REFUSAL
    for name, root in locked:
        rel = os.path.relpath(root, skills_root) if skills_root and _inside(root, skills_root) else ""
        if root in text or (rel and f"skills/{rel}" in text) or f"skills/{os.path.basename(root)}" in text: return skill_refusal(name)
    return None

# skill_usage.py:373-390, 601-607; skill_manager_guards.py:226-255
USAGE_PATH = "/tmp/synthetic-profile-placeholder/skills/.usage.json"
def _usage_file(): return Path(USAGE_PATH)
def _load_usage_strict() -> dict[str, dict[str, Any]]:
    path = _usage_file()
    data = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    if not isinstance(data, dict): raise ValueError(f"{path} holds a JSON {type(data).__name__}, not an object")
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}
def is_locked(skill_name: str) -> bool: return bool(_load_usage_strict().get(skill_name, {}).get("locked"))
BACKGROUND = False
class _Logger:
    def warning(self, *args, **kwargs): pass
logger = _Logger()
def _is_background_review() -> bool: return BACKGROUND
def _refusal(message: str, **extra: Any) -> dict[str, Any]: return {"error": message, **extra}
def _find_skill(name: str): return None
tools_pkg = types.ModuleType("tools"); tools_pkg.__path__ = []
skill_manager_tool_mod = types.ModuleType("tools.skill_manager_tool"); skill_manager_tool_mod._find_skill = _find_skill
skill_usage_mod = types.ModuleType("tools.skill_usage")
skill_usage_mod._usage_file, skill_usage_mod._load_usage_strict, skill_usage_mod.is_locked = _usage_file, _load_usage_strict, is_locked
tools_pkg.skill_manager_tool, tools_pkg.skill_usage = skill_manager_tool_mod, skill_usage_mod
sys.modules["tools"], sys.modules["tools.skill_manager_tool"], sys.modules["tools.skill_usage"] = tools_pkg, skill_manager_tool_mod, skill_usage_mod
def _locked_guard(name: str, action: str) -> Optional[dict[str, Any]]:
    if action == "create" or not name: return None
    try:
        from tools import skill_manager_tool as _smt
        from tools import skill_usage
        candidates = {name, Path(name).name}
        if existing := _smt._find_skill(name): candidates.add(existing["path"].name)
        locked = next((c for c in candidates if skill_usage.is_locked(c)), None)
    except Exception:
        logger.warning("locked skill guard lookup failed for %s", name, exc_info=True)
        if not _is_background_review(): return None
        return _refusal(f"Refusing {action} for skill '{name}': its lock state could not be verified because the skills/.usage.json sidecar is unreadable. Leave the skill alone and tell the user; they can repair the sidecar or move it aside.", _locked=True)
    if locked: return _refusal(f"Refusing {action}: {skill_refusal(locked)}", _locked=True)
    return None

class I7FReproTests(unittest.TestCase):
    def setUp(self):
        global CONFIG, CONFIG_ERROR, CURRENT_PROFILE, USAGE_PATH, BACKGROUND
        CONFIG, CONFIG_ERROR, BACKGROUND = {}, False, False
        self.tmp = Path(tempfile.mkdtemp(prefix="jarvis-m06-i7f-repro-"))
        CURRENT_PROFILE = str(self.tmp / "profile")
        (Path(CURRENT_PROFILE) / "skills" / "demo").mkdir(parents=True)
        USAGE_PATH = str(Path(CURRENT_PROFILE) / "skills" / ".usage.json")
        hermes_constants.get_hermes_home = lambda: Path(CURRENT_PROFILE)
    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)
    def test_write_approval_gate_defaults_off_and_fails_off_on_error(self):
        global CONFIG, CONFIG_ERROR
        self.assertFalse(write_approval_enabled("skills"))
        CONFIG = {"skills": {"write_approval": True}}
        self.assertTrue(write_approval_enabled("skills"))
        CONFIG_ERROR = True
        self.assertFalse(write_approval_enabled("skills"))
    def test_protected_instruction_config_defaults_on_and_fails_safe(self):
        global CONFIG, CONFIG_ERROR
        CONFIG = {}
        self.assertEqual(_protected_instruction_config(), (True, []))
        CONFIG_ERROR = True
        self.assertEqual(_protected_instruction_config(), (True, []))
    def test_agents_default_protected_mandat_needs_extra_pattern(self):
        agents, mandat = Path(CURRENT_PROFILE) / "AGENTS.md", Path(CURRENT_PROFILE) / "MANDAT.md"
        self.assertEqual(_protected_instruction_reason(str(agents), enabled=True, extra_patterns=[]), "AGENTS.md")
        self.assertIsNone(_protected_instruction_reason(str(mandat), enabled=True, extra_patterns=[]))
        self.assertEqual(_protected_instruction_reason(str(mandat), enabled=True, extra_patterns=["MANDAT.md"]), "MANDAT.md")
        self.assertIsNone(_protected_instruction_reason(str(mandat), enabled=False, extra_patterns=[]))
    def test_terminal_guard_refuses_literal_locked_skill_path(self):
        root = str((Path(CURRENT_PROFILE) / "skills" / "demo").resolve())
        self.assertIn("Skill 'demo' is locked", _code_refusal(f"open({str(Path(root) / 'SKILL.md')!r}, 'w').write('x')", [("demo", root)], None))
    def test_terminal_guard_misses_dynamic_target_and_synthetic_write_succeeds(self):
        root = str((Path(CURRENT_PROFILE) / "skills" / "demo").resolve())
        target = str(Path(root) / "SKILL.md")
        code = "with open(os.environ['TARGET'], 'w') as handle: handle.write('dynamic-write')"
        self.assertIsNone(_code_refusal(code, [("demo", root)], None))
        os.environ["TARGET"] = target
        try: exec(code, {"os": os})
        finally: os.environ.pop("TARGET", None)
        self.assertEqual(Path(target).read_text(), "dynamic-write")
    def test_corrupt_usage_sidecar_foreground_open_background_closed(self):
        global BACKGROUND
        Path(USAGE_PATH).write_text("{not-json", encoding="utf-8")
        BACKGROUND = False
        self.assertIsNone(_locked_guard("demo", "edit"))
        BACKGROUND = True
        self.assertTrue(_locked_guard("demo", "edit").get("_locked"))
    def test_posix_mode_0400_blocks_0600_allows_same_uid_write(self):
        self.assertNotEqual(os.geteuid(), 0, "run as a non-root UID")
        target = self.tmp / "mode-test.txt"
        target.write_text("initial", encoding="utf-8")
        os.chmod(target, 0o400)
        with self.assertRaises(PermissionError): target.write_text("blocked", encoding="utf-8")
        os.chmod(target, 0o600)
        target.write_text("allowed", encoding="utf-8")
        self.assertEqual(target.read_text(encoding="utf-8"), "allowed")

if __name__ == "__main__": unittest.main(verbosity=2)
