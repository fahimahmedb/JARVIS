#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -I -B -S compose_m04.py
node --experimental-strip-types m05_compose.mjs
python3 -I -B -S compose_m06.py