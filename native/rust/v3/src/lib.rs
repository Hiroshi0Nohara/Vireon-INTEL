//! Vireon-INTEL native edge runtime (v3 layer).
//!
//! Compiles to `libvireon_v3.so` / `vireon_v3.dll` (cdylib) and to a CLI
//! (`vireon_v3_cli`). Implements the Tor v3 hidden-service address algorithm
//! (rend-spec-v3) and outer descriptor parsing natively:
//!
//!   checksum = SHA3-256(".onion checksum" || pubkey || 0x03)[0:2]
//!   address  = BASE32(pubkey || checksum || 0x03) + ".onion"
//!
//! The Python core may call the exposed functions via ctypes for an accelerated
//! edge path; the pure-Python implementation in `core/tor/v3_address.py`
//! remains the always-available fallback so the product never depends on this
//! library being built.
//!
//! Build (on the target machine):
//!   cargo build --release
//! Produces `target/release/libvireon_v3.so` (Linux) or
//! `target/release/vireon_v3.dll` (Windows).

use sha3::{Digest, Sha3_256};

const ONION_VERSION: u8 = 3;
const BASE32_ALPHABET: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const CHECKSUM_PREFIX: &[u8] = b".onion checksum";

/// Base32-encode raw bytes (RFC 4648, no padding).
pub fn base32_encode(data: &[u8]) -> String {
    let mut out = String::new();
    let mut buffer: u32 = 0;
    let mut bits: u32 = 0;
    for &byte in data {
        buffer = (buffer << 8) | byte as u32;
        bits += 8;
        while bits >= 5 {
            let idx = ((buffer >> (bits - 5)) & 0x1F) as usize;
            out.push(BASE32_ALPHABET[idx] as char);
            bits -= 5;
        }
    }
    if bits > 0 {
        let idx = ((buffer << (5 - bits)) & 0x1F) as usize;
        out.push(BASE32_ALPHABET[idx] as char);
    }
    out
}

fn base32_value(c: u8) -> Option<u8> {
    match c {
        b'A'..=b'Z' => Some(c - b'A'),
        b'a'..=b'z' => Some(c - b'a'),
        b'2'..=b'7' => Some(c - b'2' + 26),
        _ => None,
    }
}

/// Base32-decode into a Vec<u8>. Returns None on invalid input.
pub fn base32_decode(text: &str) -> Option<Vec<u8>> {
    let mut out: Vec<u8> = Vec::new();
    let mut buffer: u32 = 0;
    let mut bits: u32 = 0;
    for &ch in text.trim_end_matches('=').as_bytes() {
        let v = base32_value(ch)?;
        buffer = (buffer << 5) | v as u32;
        bits += 5;
        if bits >= 8 {
            out.push(((buffer >> (bits - 8)) & 0xFF) as u8);
            bits -= 8;
        }
    }
    Some(out)
}

/// Compute the v3 checksum (2 bytes) for an identity public key.
pub fn v3_checksum(pubkey: &[u8]) -> [u8; 2] {
    let mut hasher = Sha3_256::new();
    hasher.update(CHECKSUM_PREFIX);
    hasher.update(pubkey);
    hasher.update([ONION_VERSION]);
    let digest = hasher.finalize();
    [digest[0], digest[1]]
}

/// Derive the v3 .onion address from a 32-byte identity public key.
pub fn onion_address(pubkey: &[u8]) -> Result<String, &'static str> {
    if pubkey.len() != 32 {
        return Err("identity pubkey must be 32 bytes");
    }
    let checksum = v3_checksum(pubkey);
    let mut payload = Vec::with_capacity(35);
    payload.extend_from_slice(pubkey);
    payload.extend_from_slice(&checksum);
    payload.push(ONION_VERSION);
    Ok(base32_encode(&payload).to_lowercase() + ".onion")
}

/// Validate a v3 .onion address by recomputing the embedded checksum.
pub fn address_checksum_ok(address: &str) -> bool {
    let host = address
        .trim()
        .to_lowercase()
        .trim_end_matches(".onion")
        .to_string();
    if host.len() != 56 {
        return false;
    }
    match base32_decode(&host) {
        Some(payload) if payload.len() == 35 => {
            let pubkey = &payload[0..32];
            let embedded = [payload[32], payload[33]];
            if payload[34] != ONION_VERSION {
                return false;
            }
            v3_checksum(pubkey) == embedded
        }
        _ => false,
    }
}

/// Very small split of a descriptor into key/value lines (outer fields only).
/// Returns (key, value) pairs in order; multi-line base64 blobs are returned
/// as a single value spanning until the next recognized header.
pub fn parse_descriptor_lines(text: &str) -> Vec<(String, String)> {
    let headers = [
        "hs-descriptor",
        "descriptor-lifetime",
        "descriptor-signing-key-cert",
        "revision-counter",
        "superencrypted",
        "signature",
    ];
    let mut out: Vec<(String, String)> = Vec::new();
    let lines: Vec<&str> = text.lines().collect();
    let mut i = 0;
    while i < lines.len() {
        let line = lines[i];
        if line.starts_with("-----BEGIN") {
            let mut block = vec![line.to_string()];
            i += 1;
            while i < lines.len() && !lines[i].starts_with("-----END") {
                block.push(lines[i].to_string());
                i += 1;
            }
            if i < lines.len() {
                block.push(lines[i].to_string());
                i += 1;
            }
            out.push(("descriptor_signing_key".to_string(), block.join("\n")));
            continue;
        }
        if let Some((k, v)) = line.split_once(' ') {
            let key = k.trim();
            if headers.contains(&key) {
                let mut value = v.trim().to_string();
                if key == "superencrypted" || key == "signature" {
                    i += 1;
                    let mut collected = if !value.is_empty() { vec![value.clone()] } else { vec![] };
                    while i < lines.len()
                        && !lines[i].trim().is_empty()
                        && !lines[i].split_once(' ').map(|(k, _)| headers.contains(&k.trim())).unwrap_or(false)
                    {
                        collected.push(lines[i].trim().to_string());
                        i += 1;
                    }
                    value = collected.join("\n");
                } else {
                    i += 1;
                }
                out.push((key.to_string(), value));
                continue;
            }
        }
        i += 1;
    }
    out
}

/// Convenience struct returned by descriptor parsing.
#[derive(Debug, Default)]
pub struct Descriptor {
    pub version: Option<i64>,
    pub lifetime: Option<i64>,
    pub revision_counter: Option<i64>,
    pub descriptor_signing_key: Option<String>,
    pub superencrypted: Option<String>,
    pub signature: Option<String>,
}

/// Parse the outer fields of a v3 hidden-service descriptor.
pub fn parse_descriptor(text: &str) -> Descriptor {
    let mut d = Descriptor::default();
    for (k, v) in parse_descriptor_lines(text) {
        match k.as_str() {
            "hs-descriptor" => d.version = v.trim().parse().ok(),
            "descriptor-lifetime" => d.lifetime = v.trim().parse().ok(),
            "revision-counter" => d.revision_counter = v.trim().parse().ok(),
            "descriptor_signing_key" => d.descriptor_signing_key = Some(v),
            "superencrypted" => d.superencrypted = Some(v),
            "signature" => d.signature = Some(v),
            _ => {}
        }
    }
    d
}

// ---------------------------------------------------------------------------
// C ABI (for ctypes from Python) -- opt-in; exposes the pure functions.
// ---------------------------------------------------------------------------
use std::ffi::{c_char, CStr, CString};

#[no_mangle]
pub extern "C" fn vi_v3_valid_host(host: *const c_char) -> i32 {
    if host.is_null() {
        return 0;
    }
    let s = unsafe { CStr::from_ptr(host) }.to_string_lossy();
    let host = s.trim_end_matches(".onion");
    (host.len() == 56 && host.bytes().all(|c| base32_value(c).is_some())) as i32
}

#[no_mangle]
pub extern "C" fn vi_v3_checksum_ok(address: *const c_char) -> i32 {
    if address.is_null() {
        return 0;
    }
    let s = unsafe { CStr::from_ptr(address) }.to_string_lossy();
    address_checksum_ok(&s) as i32
}

#[no_mangle]
pub extern "C" fn vi_v3_derive(pubkey: *const u8, len: usize) -> *mut c_char {
    if pubkey.is_null() || len != 32 {
        return std::ptr::null_mut();
    }
    let key = unsafe { std::slice::from_raw_parts(pubkey, len) };
    match onion_address(key) {
        Ok(addr) => CString::new(addr).unwrap().into_raw(),
        Err(_) => std::ptr::null_mut(),
    }
}

#[no_mangle]
pub extern "C" fn vi_v3_free(s: *mut c_char) {
    if !s.is_null() {
        unsafe { drop(CString::from_raw(s)) };
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base32_roundtrip() {
        let data = (0u8..32).collect::<Vec<_>>();
        let enc = base32_encode(&data);
        assert_eq!(base32_decode(&enc).unwrap(), data);
    }

    #[test]
    fn address_roundtrip_and_checksum() {
        let pubkey = (0u8..32).collect::<Vec<_>>();
        let addr = onion_address(&pubkey).unwrap();
        assert!(addr.ends_with(".onion"));
        assert_eq!(addr.len(), 62);
        assert!(address_checksum_ok(&addr));
        // tamper -> fails
        let mut bad = addr.clone();
        bad.replace_range(10..11, "z");
        assert!(!address_checksum_ok(&bad));
    }

    #[test]
    fn descriptor_parse() {
        let desc = "hs-descriptor 3\ndescriptor-lifetime 180\nrevision-counter 42\n";
        let d = parse_descriptor(desc);
        assert_eq!(d.version, Some(3));
        assert_eq!(d.revision_counter, Some(42));
    }
}
