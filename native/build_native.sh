#!/usr/bin/env bash
# Build vireon_native shared library for Linux/macOS.
#   Linux  -> native/vireon_native.so
#   macOS  -> native/vireon_native.dylib
set -euo pipefail
cd "$(dirname "$0")"
SYS=$(uname -s)
case "$SYS" in
  Darwin) OUT="vireon_native.dylib"; FLAGS="-dynamiclib" ;;
  *)      OUT="vireon_native.so";   FLAGS="-shared -fPIC" ;;
esac
echo "Building $OUT ..."
cc -O2 $FLAGS -o "$OUT" vireon_native.c
echo "Built $(pwd)/$OUT"
