#!/bin/sh
set -eu
printf 'Python: '; python3 --version
printf 'Node: '; node --version
python3 run_m04_producer.py > terminal-python.log 2>&1
node --experimental-strip-types --test m04-m05-actual-producer.integration.test.mjs > terminal-node.log 2>&1
cat terminal-python.log
cat terminal-node.log
