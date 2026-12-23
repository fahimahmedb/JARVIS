"""Record a health sample without opening a conversation or invoking a model."""
import datetime
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent

def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=8)

health = run("curl", "-fsS", "--max-time", "5", "--unix-socket", str(root / "qwen.sock"), "http://localhost/health")
chat = run("curl", "-fsS", "--max-time", "5", "--unix-socket", str(root / "conversation/chat.sock"), "http://localhost:18765/")
services = {}
for unit in ("jarvis-qwen", "jarvis-chat"):
    result = run("systemctl", "--user", "show", unit, "-p", "ActiveState", "-p", "NRestarts", "-p", "MemoryCurrent")
    services[unit] = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
sample = {
    "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "model": health.returncode == 0 and json.loads(health.stdout).get("status") == "ok",
    "chat": chat.returncode == 0 and "JARVIS · Conversations" in chat.stdout,
    "services": services,
}
print(json.dumps(sample))
sys.exit(0 if sample["model"] and sample["chat"] else 1)
