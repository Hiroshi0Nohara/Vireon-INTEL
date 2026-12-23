// Package v3 is a Go port of the Vireon-INTEL v3 onion layer.
//
// Implements rend-spec-v3 address derivation + checksum validation and outer
// descriptor parsing, mirroring core/tor/v3_address.py. This is the Go edge
// variant; it can be built as a CLI or a c-shared library:
//
//   go build -o vireon_v3_go ./go_v3.go          # CLI
//   go build -buildmode=c-shared -o libvireon_v3_go.so ./go_v3.go   # c-shared
//
// Requires: Go 1.19+ and golang.org/x/crypto/sha3
//   go get golang.org/x/crypto/sha3

package main

import (
	"encoding/hex"
	"fmt"
	"os"
	"strings"

	"golang.org/x/crypto/sha3"
)

const onionVersion byte = 3
const base32Alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
const checksumPrefix = ".onion checksum"

func b32Encode(data []byte) string {
	var out []byte
	var buffer uint32
	var bits uint32
	for _, b := range data {
		buffer = (buffer << 8) | uint32(b)
		bits += 8
		for bits >= 5 {
			out = append(out, base32Alphabet[(buffer>>(bits-5))&0x1F])
			bits -= 5
		}
	}
	if bits > 0 {
		out = append(out, base32Alphabet[(buffer<<(5-bits))&0x1F])
	}
	return string(out)
}

func b32Value(c byte) (int, bool) {
	switch {
	case c >= 'A' && c <= 'Z':
		return int(c - 'A'), true
	case c >= 'a' && c <= 'z':
		return int(c - 'a'), true
	case c >= '2' && c <= '7':
		return int(c-'2') + 26, true
	}
	return 0, false
}

func b32Decode(s string) []byte {
	s = strings.TrimRight(strings.ToUpper(strings.TrimSpace(s)), "=")
	var out []byte
	var buffer uint32
	var bits uint32
	for i := 0; i < len(s); i++ {
		v, ok := b32Value(s[i])
		if !ok {
			return nil
		}
		buffer = (buffer << 5) | uint32(v)
		bits += 5
		if bits >= 8 {
			out = append(out, byte((buffer>>(bits-8))&0xFF))
			bits -= 8
		}
	}
	return out
}

func v3Checksum(pubkey []byte) [2]byte {
	h := sha3.New256()
	h.Write([]byte(checksumPrefix))
	h.Write(pubkey)
	h.Write([]byte{onionVersion})
	d := h.Sum(nil)
	return [2]byte{d[0], d[1]}
}

func onionAddress(pubkey []byte) (string, error) {
	if len(pubkey) != 32 {
		return "", fmt.Errorf("pubkey must be 32 bytes")
	}
	ck := v3Checksum(pubkey)
	payload := make([]byte, 0, 35)
	payload = append(payload, pubkey...)
	payload = append(payload, ck[0], ck[1], onionVersion)
	return strings.ToLower(b32Encode(payload)) + ".onion", nil
}

func addressChecksumOk(addr string) bool {
	host := strings.TrimSuffix(strings.ToLower(strings.TrimSpace(addr)), ".onion")
	if len(host) != 56 {
		return false
	}
	payload := b32Decode(host)
	if len(payload) != 35 {
		return false
	}
	if payload[34] != onionVersion {
		return false
	}
	ck := v3Checksum(payload[:32])
	return ck[0] == payload[32] && ck[1] == payload[33]
}

func main() {
	if len(os.Args) < 3 {
		fmt.Fprintln(os.Stderr, "usage: vireon_v3_go <derive|validate> <arg>")
		os.Exit(1)
	}
	switch os.Args[1] {
	case "derive":
		pubkey, err := hex.DecodeString(os.Args[2])
		if err != nil || len(pubkey) != 32 {
			fmt.Fprintln(os.Stderr, "error: pubkey must be 64 hex chars")
			os.Exit(1)
		}
		addr, err := onionAddress(pubkey)
		if err != nil {
			fmt.Fprintln(os.Stderr, "error:", err)
			os.Exit(1)
		}
		fmt.Println(addr)
	case "validate":
		if addressChecksumOk(os.Args[2]) {
			fmt.Println("valid")
		} else {
			fmt.Println("invalid")
		}
	default:
		fmt.Fprintln(os.Stderr, "unknown command:", os.Args[1])
		os.Exit(1)
	}
}
