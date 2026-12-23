#!/usr/bin/env bash
# Build the Vireon-INTEL v3 edge runtime (Rust).
# Requires: Rust toolchain (rustc + cargo). Install via https://rustup.rs
set -euo pipefail
cd "$(dirname "$0")/v3"
echo "Building vireon_v3 (release)..."
cargo build --release
echo
echo "Built:"
echo "  lib:   target/release/libvireon_v3.so  (Linux) / vireon_v3.dll (Windows)"
echo "  cli:   target/release/vireon_v3_cli"
echo
echo "Sanity check (derive from pubkey 00..1f):"
./target/release/vireon_v3_cli derive 000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
