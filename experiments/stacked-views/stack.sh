#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
/usr/bin/python3 -I -B stack.py
for g in F1 F2 F3; do
  /usr/bin/python3 -I -B stacked.py measure 100 0 "results/$g" results/ref/ref.json > "results/$g.log"
done
