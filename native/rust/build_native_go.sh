#!/usr/bin/env bash
# Build the Vireon-INTEL v3 edge runtime (Go variant).
# Requires: Go 1.19+ and golang.org/x/crypto/sha3
set -euo pipefail
cd "$(dirname "$0")/v3"
echo "Fetching sha3 dependency..."
go mod init vireon_v3_go 2>/dev/null || true
go get golang.org/x/crypto/sha3
echo "Building CLI..."
go build -o vireon_v3_go ./go_v3.go
echo
echo "Built ./vireon_v3_go"
echo "Sanity check:"
./vireon_v3_go derive 000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
