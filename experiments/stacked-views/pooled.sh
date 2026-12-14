#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
/usr/bin/python3 -I -B tune.py
for g in E1 E2 E3; do
  /usr/bin/python3 -I -B pooled.py measure 100 0 "results/$g" results/ref/ref.json > "results/$g.log"
done
