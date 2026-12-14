#!/bin/sh
# Run only from a fresh copy with no directory named like the requested prefix.
set -eu
umask 077
prefix=${1:-fresh}
case "$prefix" in ''|*[!a-zA-Z0-9_-]*) echo "invalid prefix" >&2; exit 2;; esac
for suffix in A1 B1 B2 A2; do test ! -e "$prefix$suffix"; done
gcc -std=c11 -O2 -Wall -Wextra -Wno-deprecated-declarations -o peer peer.c -lcrypto
for suffix in A1 B1 B2 A2; do
 case $suffix in A*) gap=0;; B*) gap=2000000;; esac
 /usr/bin/python3 -IB run.py "$prefix$suffix" 12 24 "$gap"
done
/usr/bin/python3 -IB convert.py "$prefix"A1 "$prefix"B1 "$prefix"B2 "$prefix"A2
for arm in A B; do
 /usr/bin/python3 -IB audit.py "$prefix"${arm}1 "$prefix"${arm}2 > "$prefix"${arm}.json
done
