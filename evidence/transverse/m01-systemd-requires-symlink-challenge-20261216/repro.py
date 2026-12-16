"""Reproduce an implicit systemd Requires dependency via a .requires symlink.

This source-derived test copies the PR113 main-file AWK matcher. It uses only
temporary unit files and systemd-analyze verify; it never contacts a manager.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

AWK_MATCHER = r"""
function inspect(line, value, count, items, i) {
    if (line !~ /^[[:space:]]*(Requires|Wants|BindsTo|Upholds)=/) return
    value=line
    sub(/^[[:space:]]*[^=]+=/, "", value)
    count=split(value, items, /[[:space:]]+/)
    for (i=1; i<=count; i++) {
        if (items[i] == "quant-local-model.service") found=1
    }
}
{
    if (continued) logical=logical " " $0
    else logical=$0
    if (logical ~ /\\[[:space:]]*$/) {
        sub(/\\[[:space:]]*$/, "", logical)
        continued=1
        next
    }
    continued=0
    inspect(logical)
    logical=""
}
END {
    if (continued) inspect(logical)
    exit(found ? 0 : 1)
}
"""


def matcher_detects_pull_in(path):
    result = subprocess.run(
        ["awk", AWK_MATCHER, str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def main():
    analyze = shutil.which("systemd-analyze")
    if not analyze:
        raise SystemExit("BLOCK_SYSTEMD_ANALYZE_NOT_INSTALLED")
    version = subprocess.run(
        [analyze, "--version"], capture_output=True, text=True, check=True
    ).stdout.splitlines()[0]

    with tempfile.TemporaryDirectory(prefix="jarvis-transverse-requires-link-") as td:
        unitdir = Path(td) / "units"
        unitdir.mkdir()
        main_unit = unitdir / "jarvis-oracle.service"
        main_unit.write_text(
            "[Unit]\n"
            "Description=Synthetic JARVIS Oracle\n"
            "After=telemetry.service\n"
            "Requisite=telemetry.service\n"
            "[Service]\n"
            "Type=oneshot\n"
            "ExecStart=/usr/bin/true\n"
        )
        telemetry = unitdir / "telemetry.service"
        telemetry.write_text(
            "[Unit]\nDescription=Synthetic telemetry\n"
            "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n"
        )

        matcher_before = matcher_detects_pull_in(main_unit)
        baseline = subprocess.run(
            [analyze, "verify", "--man=no", str(main_unit), str(telemetry)],
            capture_output=True,
            text=True,
            check=False,
        )

        requires_dir = unitdir / "jarvis-oracle.service.requires"
        requires_dir.mkdir()
        (requires_dir / "quant-local-model.service").symlink_to(
            unitdir / "quant-local-model.service"
        )

        matcher_after = matcher_detects_pull_in(main_unit)
        missing_target = subprocess.run(
            [analyze, "verify", "--man=no", str(main_unit), str(telemetry)],
            capture_output=True,
            text=True,
            check=False,
        )

        quant = unitdir / "quant-local-model.service"
        quant.write_text(
            "[Unit]\nDescription=Synthetic Quant model\n"
            "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n"
        )
        with_target = subprocess.run(
            [
                analyze,
                "verify",
                "--man=no",
                str(main_unit),
                str(telemetry),
                str(quant),
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        assert matcher_before is False
        assert baseline.returncode == 0
        assert matcher_after is False
        assert missing_target.returncode != 0
        assert "Unit quant-local-model.service not found." in missing_target.stderr
        assert with_target.returncode == 0

    print(
        {
            "systemd": version,
            "matcher_before_symlink": "PASS_NO_PULL_IN_FOUND",
            "baseline_verify": "PASS",
            "matcher_after_requires_symlink": "PASS_NO_PULL_IN_FOUND",
            "verify_with_missing_requires_target": "EXPECTED_FAIL_UNIT_NOT_FOUND",
            "verify_with_synthetic_quant_target": "PASS",
            "assertions": 6,
            "scope": "temporary unit files only; no live manager or service",
        }
    )


if __name__ == "__main__":
    main()
