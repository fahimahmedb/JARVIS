#!/usr/bin/env bash
# Retired 2026-12-15: this historical runner is incompatible with the active M02 mandate.
set -Eeuo pipefail
printf '%s\n' 'BLOCK_LEGACY_M02_QUANT_COUPLED_RUNNER'
printf '%s\n' 'This runner is retired: it depends on Quant-owned runtime artifacts and changes Quant service state.'
printf '%s\n' 'Do not execute. A replacement must use JARVIS-owned artifacts and an admitted isolated envelope.'
exit 2
