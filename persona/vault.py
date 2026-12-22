"""The encrypted file left on the computer after the document is gone.

It holds no birthdate, name, document number or picture. Nothing in it is
readable without the passphrase, and apps are never meant to read it: they ask
a question (see protocol.py) and the user approves the answer.
"""
import base64
import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

_AAD = b"offline-persona vault v1"
MIN_PASSPHRASE = 8


class VaultError(ValueError):
    pass


def derive_key(passphrase: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(passphrase.encode())


def create(path: Path, passphrase: str, method: str) -> None:
    """Record that an adult was enrolled. Call only after the age check passes."""
    if len(passphrase) < MIN_PASSPHRASE:
        raise VaultError(f"use a passphrase of at least {MIN_PASSPHRASE} characters")
    record = {"over18": True, "method": method, "secret": os.urandom(32).hex()}
    salt, nonce = os.urandom(16), os.urandom(12)
    sealed = AESGCM(derive_key(passphrase, salt)).encrypt(nonce, json.dumps(record).encode(), _AAD)
    body = {name: base64.b64encode(value).decode()
            for name, value in (("salt", salt), ("nonce", nonce), ("data", sealed))}
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise VaultError(f"{path} already exists") from None
    with os.fdopen(fd, "w") as f:
        json.dump(body, f)


def open_vault(path: Path, passphrase: str) -> dict:
    try:
        body = json.loads(Path(path).read_text())
        salt, nonce, data = (base64.b64decode(body[k]) for k in ("salt", "nonce", "data"))
        return json.loads(AESGCM(derive_key(passphrase, salt)).decrypt(nonce, data, _AAD))
    except FileNotFoundError:
        raise VaultError("no vault yet; run enroll first") from None
    except (InvalidTag, KeyError, ValueError, TypeError):
        raise VaultError("wrong passphrase, or the vault is damaged") from None
