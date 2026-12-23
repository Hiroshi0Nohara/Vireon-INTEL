/*
 * vireon_native.c - Vireon-INTEL native acceleration core.
 *
 * A single self-contained C source that compiles to:
 *   - vireon_native.dll  on Windows (MinGW/MSVC)
 *   - vireon_native.so   on Linux
 *   - vireon_native.dylib on macOS
 *
 * The Python core loads it via ctypes and calls these functions for the
 * performance-sensitive inner loops (v3 base32 encode/decode, fast content
 * hashing, and v3 address charset validation). It is genuinely load-bearing:
 * if the library is absent the Python layer falls back to pure-Python
 * equivalents, so the product remains self-contained either way.
 *
 * Exported functions (cdecl):
 *   const char* vi_b32_encode(const unsigned char* data, int len);
 *   int         vi_b32_decode(const char* text, unsigned char* out, int* outlen);
 *   int         vi_is_valid_v3_host(const char* host);
 *   uint64_t    vi_fnv1a64(const unsigned char* data, size_t len);
 *
 * Thread-safe: no global mutable state.
 */

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
  #define VI_EXPORT __declspec(dllexport)
#else
  #define VI_EXPORT __attribute__((visibility("default")))
#endif

static const char B32_ALPHABET[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

/* Base32 encode: caller must free() the returned string. */
VI_EXPORT char* vi_b32_encode(const unsigned char* data, int len) {
    if (!data || len < 0) return NULL;
    /* output bits = 8*len; chars = ceil(8*len/5); plus NUL */
    int chars = (len * 8 + 4) / 5;
    char* out = (char*)malloc((size_t)chars + 1);
    if (!out) return NULL;
    uint32_t buffer = 0;
    int bits = 0;
    int oi = 0;
    for (int i = 0; i < len; i++) {
        buffer = (buffer << 8) | data[i];
        bits += 8;
        while (bits >= 5) {
            out[oi++] = B32_ALPHABET[(buffer >> (bits - 5)) & 0x1F];
            bits -= 5;
        }
    }
    if (bits > 0) {
        out[oi++] = B32_ALPHABET[(buffer << (5 - bits)) & 0x1F];
    }
    out[oi] = '\0';
    return out;
}

static int b32_value(char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a';
    if (c >= '2' && c <= '7') return c - '2' + 26;
    return -1;
}

/* Base32 decode. Returns 1 on success, 0 on failure.
 * Expects text without trailing '='; caller passes out buffer. */
VI_EXPORT int vi_b32_decode(const char* text, unsigned char* out, int* outlen) {
    if (!text || !out || !outlen) return 0;
    size_t len = strlen(text);
    uint32_t buffer = 0;
    int bits = 0, oi = 0;
    for (size_t i = 0; i < len; i++) {
        int v = b32_value(text[i]);
        if (v < 0) return 0;
        buffer = (buffer << 5) | (uint32_t)v;
        bits += 5;
        if (bits >= 8) {
            out[oi++] = (unsigned char)((buffer >> (bits - 8)) & 0xFF);
            bits -= 8;
        }
    }
    *outlen = oi;
    return 1;
}

/* Validate a v3 .onion host (56 base32 chars, correct charset). */
VI_EXPORT int vi_is_valid_v3_host(const char* host) {
    if (!host) return 0;
    size_t len = strlen(host);
    if (len != 56) return 0;
    for (size_t i = 0; i < len; i++) {
        if (b32_value(host[i]) < 0) return 0;
    }
    return 1;
}

/* FNV-1a 64-bit content hash for fast dedup. */
VI_EXPORT uint64_t vi_fnv1a64(const unsigned char* data, size_t len) {
    uint64_t h = 0xcbf29ce484222325ULL;
    if (!data) return h;
    for (size_t i = 0; i < len; i++) {
        h ^= data[i];
        h *= 0x100000001b3ULL;
    }
    return h;
}
