"""Small helpers for a clan run by a Home Assistant and shared with app users.

The phone's format is in the app's ``src/e2e/crypto.ts``. A message is signed with the sender's
Ed25519 key, locked with the clan's key, and stored under its epoch. The app checks every byte;
this module makes the Home Assistant side write the same bytes.
"""

from __future__ import annotations

import base64
import json
import os
import time
from typing import Any

from nacl.public import PublicKey, SealedBox
from nacl.secret import SecretBox
from nacl.signing import SigningKey, VerifyKey
from nacl.utils import random as nacl_random

from . import home_keys as K

MAX_POINTS = 1000
MAX_PEOPLE = 30
OLDEST = 946684800


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def unb64(text: str) -> bytes:
    return base64.b64decode(text)


def new_key() -> str:
    return b64(os.urandom(32))


def new_secret() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")


def key_hash(key: str) -> str:
    """The fingerprint the app uses for a clan key (no personalization)."""
    return b64(K._hash(unb64(key), 32))


def seal_key(key: str, box_public: str) -> str:
    """Lock the 32-byte clan key for one phone's X25519 public key."""
    return b64(SealedBox(PublicKey(unb64(box_public))).encrypt(unb64(key)))


def sign_text(dev: dict[str, Any], text: str) -> str:
    return b64(SigningKey(unb64(dev["is"])).sign(text.encode()).signature)


def seal_envelope(circle: str, epoch: int, key: str, dev: dict[str, Any], message: Any, now: int | None = None) -> dict[str, Any]:
    body = {"v": 1, "c": circle, "e": int(epoch), "d": dev["id"], "t": int(now if now is not None else time.time()), "m": message}
    body["s"] = sign_text(dev, K.canonical(body))
    plain = K.canonical(body).encode()
    sealed = bytes(SecretBox(unb64(key)).encrypt(plain, nacl_random(24)))
    return {"circle": circle, "epoch": int(epoch), "device": dev["id"], "sealed": b64(sealed)}


def open_envelope(env: dict[str, Any], circle: str, epoch: int, key: str, devices: dict[str, str]) -> tuple[Any, str, int]:
    """Open one app envelope. ``devices`` maps device id -> sign public key (base64)."""
    raw = unb64(env["sealed"])
    if len(raw) < 24: raise ValueError("bad envelope")
    plain = SecretBox(unb64(key)).decrypt(raw)
    body = json.loads(plain)
    if body.get("v") != 1 or body.get("c") != circle or body.get("e") != int(epoch): raise ValueError("envelope moved")
    dev_id = body.get("d")
    sign_public = devices.get(dev_id)
    if not sign_public or env.get("device") != dev_id: raise ValueError("unknown sender")
    sig = unb64(body["s"])
    unsigned = {k: v for k, v in body.items() if k != "s"}
    VerifyKey(unb64(sign_public)).verify(K.canonical(unsigned).encode(), sig)
    return body["m"], dev_id, int(body.get("t") or 0)


def lock_with(secret: str, value: Any) -> str:
    """Lock JSON with the 43-character secret after ``#`` in an invite link."""
    key = base64.urlsafe_b64decode(secret + "=")
    if len(key) != 32: raise ValueError("bad secret")
    nonce = nacl_random(24)
    sealed = SecretBox(key).encrypt(K.canonical(value).encode(), nonce)
    return b64(bytes(sealed))


def unlock_with(secret: str, sealed: str) -> dict[str, Any]:
    key = base64.urlsafe_b64decode(secret + "=")
    if len(key) != 32: raise ValueError("bad secret")
    raw = unb64(sealed)
    plain = SecretBox(key).decrypt(raw)
    out = json.loads(plain)
    if not isinstance(out, dict): raise ValueError("not an invite hello")
    return out
