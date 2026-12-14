#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
test ! -e results
mkdir results
sha256sum -c WORKER.sha256
run() { /usr/bin/python3 -I -B views.py "$@"; }
run ref 100 0 results/ref
for g in A1 B1 C1 C2 B2 A2 D1 D2 D3; do
  n=12
  case "$g" in A*)k=0;; B*)k=1;; C*)k=3;; D*)n=100;k=0;; esac
  run measure "$n" "$k" "results/$g" results/ref/ref.json > "results/$g.log"
done
