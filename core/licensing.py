"""Per-seat licensing: offline, machine-bound, HMAC-SHA256 signed keys."""

import base64
import hashlib
import hmac
import json
import os
import platform
import socket
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, Optional

from config import Config

EDITION_KEYS = {
    "community": "Community (single user, evaluation)",
    "professional": "Professional (per-seat commercial)",
    "enterprise": "Enterprise (multi-seat / team)",
}
DEFAULT_DAYS = 0


def _secret():
    s = os.getenv("VIREON_LICENSE_SECRET", "").strip()
    return s or "vireon-dev-license-secret-please-change"


def _b64encode(data): return base64.urlsafe_b64encode(data).decode()
def _b64decode(data): return base64.urlsafe_b64decode(data.encode() + b"=" * (-len(data) % 4))


def machine_fingerprint() -> str:
    parts = [platform.node(), platform.machine(), platform.system()]
    try:
        parts.append(str(uuid.getnode()))
    except Exception:
        pass
    try:
        parts.append(socket.gethostname())
    except Exception:
        pass
    return hashlib.sha256("|".join(parts).encode("utf-8", "ignore")).hexdigest()[:16]


def _normalize(licensee, edition, seats, expiry, machine):
    return json.dumps({"licensee": licensee.strip(), "edition": edition, "seats": int(seats),
                       "expiry": expiry or "", "machine": machine or ""}, sort_keys=True)


class LicenseManager:
    def __init__(self, db_path=None):
        self.config = Config()
        self.db_path = db_path or self.config.DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def _ensure_table(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS license_info (
                id INTEGER PRIMARY KEY AUTOINCREMENT, licensee TEXT, edition TEXT, seats INTEGER,
                machine_fingerprint TEXT, issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                valid_until TIMESTAMP, is_active BOOLEAN DEFAULT 1)""")
            db.commit()

    def generate_key(self, licensee, edition="professional", seats=1, days=DEFAULT_DAYS,
                     bind_to_machine=True):
        if edition not in EDITION_KEYS:
            raise ValueError(f"Unknown edition: {edition}")
        expiry = ""
        if days and days > 0:
            expiry = (datetime.utcnow() + timedelta(days=days)).strftime("%Y-%m-%d")
        machine = machine_fingerprint() if bind_to_machine else ""
        payload = _b64encode(json.dumps({"licensee": licensee.strip(), "edition": edition,
                                         "seats": int(seats), "expiry": expiry,
                                         "machine": machine}, sort_keys=True).encode())
        body = _normalize(licensee, edition, seats, expiry, machine)
        sig = hmac.new(_secret().encode(), body.encode(), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def validate_key(self, key, bind_to_machine=True):
        try:
            payload, _, sig = key.strip().partition(".")
            if not payload or not sig:
                return {"success": False, "message": "Malformed license key."}
            data = json.loads(_b64decode(payload))
            body = _normalize(data.get("licensee",""), data.get("edition",""),
                              data.get("seats",0), data.get("expiry",""), data.get("machine",""))
            expected = hmac.new(_secret().encode(), body.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, expected):
                return {"success": False, "message": "Invalid license signature."}
            if data.get("expiry"):
                exp = datetime.strptime(data["expiry"], "%Y-%m-%d")
                if exp < datetime.utcnow():
                    return {"success": False, "message": f"License expired {data['expiry']}."}
            if bind_to_machine and data.get("machine") and \
                    not hmac.compare_digest(data["machine"], machine_fingerprint()):
                return {"success": False, "message": "License bound to a different machine."}
            return {"success": True, "licensee": data.get("licensee"), "edition": data.get("edition"),
                    "seats": data.get("seats"), "expiry": data.get("expiry") or None,
                    "machine_bound": bool(data.get("machine")), "message": "License valid."}
        except Exception as exc:
            return {"success": False, "message": f"License validation error: {exc}"}

    def activate(self, key):
        result = self.validate_key(key)
        if not result["success"]:
            return result
        self._ensure_table()
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE license_info SET is_active = 0")
            db.execute("""INSERT INTO license_info
                (licensee,edition,seats,machine_fingerprint,issued_at,valid_until,is_active)
                VALUES (?,?,?,?,?,?,1)""",
                       (result.get("licensee",""), result.get("edition",""), result.get("seats",1),
                        machine_fingerprint(), datetime.utcnow(), result.get("expiry")))
            db.commit()
        return {**result, "message": "License activated."}

    def status(self):
        self._ensure_table()
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM license_info WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()
            if not row:
                return {"licensed": False, "edition": None, "message": "Not licensed."}
            return {"licensed": True, "licensee": row["licensee"], "edition": row["edition"],
                    "seats": row["seats"], "machine_fingerprint": row["machine_fingerprint"],
                    "issued_at": row["issued_at"], "valid_until": row["valid_until"]}


_license_manager = LicenseManager()


def get_license_manager():
    return _license_manager
