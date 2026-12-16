"""Source-derived systemd [Install] Also timer-path counterexample.

Only temporary filesystem roots are passed to systemctl --root. No live manager
or host unit is contacted. The fixture models the PR101 installable timer.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path


def main():
    systemctl = shutil.which("systemctl")
    if not systemctl:
        raise SystemExit("BLOCK_SYSTEMCTL_NOT_INSTALLED")
    version = subprocess.run(
        [systemctl, "--version"], capture_output=True, text=True, check=True
    ).stdout.splitlines()[0]

    with tempfile.TemporaryDirectory(prefix="jarvis-transverse-also-timer-") as td:
        root = Path(td)
        unitdir = root / "usr/lib/systemd/system"
        unitdir.mkdir(parents=True)
        (unitdir / "timers.target").write_text(
            "[Unit]\nDescription=Synthetic timers target\n"
        )
        (unitdir / "multi-user.target").write_text(
            "[Unit]\nDescription=Synthetic multi-user target\n"
        )
        # The PR101 service has no [Install] section.
        (unitdir / "jarvis-oracle.service").write_text(
            "[Unit]\nDescription=Synthetic JARVIS service\n"
            "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n"
        )
        (unitdir / "quant-local-model.service").write_text(
            "[Unit]\nDescription=Synthetic Quant model unit\n"
            "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n"
            "[Install]\nWantedBy=multi-user.target\n"
        )
        # The actual PR101 installable unit is the timer. Add the hypothetical
        # Also directive here to test whether the PR108 service-only check covers it.
        (unitdir / "jarvis-oracle.timer").write_text(
            "[Unit]\nDescription=Synthetic JARVIS timer\n"
            "[Timer]\nOnBootSec=2min\nUnit=jarvis-oracle.service\n"
            "[Install]\nWantedBy=timers.target\n"
            "Also=quant-local-model.service\n"
        )

        result = subprocess.run(
            [systemctl, f"--root={root}", "enable", "jarvis-oracle.timer"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise SystemExit(
                f"FAIL_SYSTEMCTL_ROOT_ENABLE_TIMER={result.returncode}\n"
                f"{result.stdout}\n{result.stderr}"
            )

        link_root = root / "etc/systemd/system"
        links = sorted(
            str(path.relative_to(link_root))
            for path in link_root.rglob("*")
            if path.is_symlink()
        )
        expected = [
            "multi-user.target.wants/quant-local-model.service",
            "timers.target.wants/jarvis-oracle.timer",
        ]
        if links != expected:
            raise SystemExit(f"FAIL_LINK_SET expected={expected!r} actual={links!r}")
        print(
            {
                "systemd": version,
                "command": "systemctl --root=<temporary-root> enable jarvis-oracle.timer",
                "returncode": result.returncode,
                "created_links": links,
                "quant_enabled": True,
                "scope": "temporary root only; no live manager or host unit changed",
            }
        )


if __name__ == "__main__":
    main()
