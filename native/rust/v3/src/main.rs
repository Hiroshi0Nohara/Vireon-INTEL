//! Vireon-INTEL v3 edge runtime CLI.
//!
//! Usage:
//!   vireon_v3_cli derive <pubkey-hex>        # derive .onion address from 32-byte ed25519 pubkey
//!   vireon_v3_cli validate <onion-address>   # check the v3 checksum
//!   vireon_v3_cli parse <descriptor-file>    # print outer descriptor fields
//!
//! Build: cargo build --release  (then target/release/vireon_v3_cli)

use std::fs;
use vireon_v3::{address_checksum_ok, onion_address, parse_descriptor};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        eprintln!("usage: vireon_v3_cli <derive|validate|parse> <arg>");
        std::process::exit(1);
    }
    match args[1].as_str() {
        "derive" => {
            let hex = &args[2];
            match hex_to_bytes(hex) {
                Ok(pubkey) if pubkey.len() == 32 => {
                    match onion_address(&pubkey) {
                        Ok(addr) => println!("{}", addr),
                        Err(e) => { eprintln!("error: {}", e); std::process::exit(1); }
                    }
                }
                _ => { eprintln!("error: pubkey must be 64 hex chars (32 bytes)"); std::process::exit(1); }
            }
        }
        "validate" => {
            println!("{}", if address_checksum_ok(&args[2]) { "valid" } else { "invalid" });
        }
        "parse" => {
            let text = fs::read_to_string(&args[2]).unwrap_or_default();
            let d = parse_descriptor(&text);
            println!("version: {:?}", d.version);
            println!("lifetime: {:?}", d.lifetime);
            println!("revision_counter: {:?}", d.revision_counter);
            println!("has_signing_key: {}", d.descriptor_signing_key.is_some());
            println!("has_superencrypted: {}", d.superencrypted.is_some());
            println!("has_signature: {}", d.signature.is_some());
        }
        other => { eprintln!("unknown command: {}", other); std::process::exit(1); }
    }
}

fn hex_to_bytes(s: &str) -> Result<Vec<u8>, ()> {
    let s = s.trim();
    if s.len() % 2 != 0 {
        return Err(());
    }
    (0..s.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&s[i..i + 2], 16).map_err(|_| ()))
        .collect()
}
