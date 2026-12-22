"""The profile, picture and bookmarks, encrypted in one folder on this computer.

A random key encrypts the files; your passphrase encrypts that key. There is no
way to recover the data if the passphrase is forgotten.
"""
import base64
import io
import json
import os
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .vault import MIN_PASSPHRASE, derive_key

PICTURE_SIZE = 320
KEY_FILE = "key.json"
# Every kind of file the app keeps. Earlier versions saved these unencrypted.
NAMES = ("profile.json", "picture.png", "bookmarks.json")
_AAD = b"offline-persona data key v1"


def default_folder() -> Path:
    return Path.home() / ".offline-persona"


def _write(path: Path, data: bytes) -> None:
    """Replace the file in one step, so a crash cannot leave half a file."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, path)


class Safe:
    """An unlocked data folder."""

    def __init__(self, folder: Path, key: bytes):
        self.folder, self._key = folder, key

    @staticmethod
    def exists(folder: Path) -> bool:
        return (folder / KEY_FILE).is_file()

    @classmethod
    def create(cls, folder: Path, passphrase: str) -> "Safe":
        if len(passphrase) < MIN_PASSPHRASE:
            raise ValueError(f"use a passphrase of at least {MIN_PASSPHRASE} characters")
        if cls.exists(folder):
            raise ValueError("a passphrase is already set")
        key, salt, nonce = os.urandom(32), os.urandom(16), os.urandom(12)
        wrapped = AESGCM(derive_key(passphrase, salt)).encrypt(nonce, key, _AAD)
        body = {name: base64.b64encode(value).decode()
                for name, value in (("salt", salt), ("nonce", nonce), ("key", wrapped))}
        _write(folder / KEY_FILE, json.dumps(body).encode())
        safe = cls(folder, key)
        safe.encrypt_old_files()
        return safe

    @classmethod
    def open(cls, folder: Path, passphrase: str) -> "Safe":
        try:
            body = json.loads((folder / KEY_FILE).read_text())
            salt, nonce, wrapped = (base64.b64decode(body[n]) for n in ("salt", "nonce", "key"))
            key = AESGCM(derive_key(passphrase, salt)).decrypt(nonce, wrapped, _AAD)
        except (OSError, InvalidTag, KeyError, ValueError, TypeError):
            raise ValueError("wrong passphrase, or the key file is damaged") from None
        safe = cls(folder, key)
        safe.encrypt_old_files()
        return safe

    def _path(self, name: str) -> Path:
        return self.folder / f"{name}.enc"

    def read(self, name: str):
        """The decrypted file, or None. A damaged file raises rather than being replaced."""
        try:
            data = self._path(name).read_bytes()
        except FileNotFoundError:
            return None
        try:
            return AESGCM(self._key).decrypt(data[:12], data[12:], name.encode())
        except (InvalidTag, ValueError):
            raise ValueError(f"{name} is damaged or was altered") from None

    def write(self, name: str, data: bytes) -> None:
        nonce = os.urandom(12)
        _write(self._path(name), nonce + AESGCM(self._key).encrypt(nonce, data, name.encode()))

    def read_json(self, name: str, default):
        data = self.read(name)
        return default if data is None else json.loads(data)

    def write_json(self, name: str, value) -> None:
        self.write(name, json.dumps(value).encode())

    def encrypt_old_files(self) -> None:
        """Encrypt anything saved unencrypted, then remove the readable copy.

        A readable file that differs from the encrypted one is left alone.
        """
        for name in NAMES:
            old = self.folder / name
            if not old.is_file():
                continue
            data = old.read_bytes()
            if self.read(name) is None:
                self.write(name, data)
            if self.read(name) == data:
                old.unlink()


def load_profile(safe: Safe) -> dict:
    return safe.read_json("profile.json", {"name": "", "bio": ""})


def save_profile(safe: Safe, name: str, bio: str) -> None:
    safe.write_json("profile.json", {"name": name, "bio": bio})


def set_picture(safe: Safe, source: Path) -> None:
    """Keep a small copy. Re-saving the pixels drops location and camera details."""
    from PIL import Image, ImageOps

    with Image.open(source) as original:
        upright = ImageOps.exif_transpose(original).convert("RGB")
    square = ImageOps.fit(upright, (PICTURE_SIZE, PICTURE_SIZE))
    clean = Image.new("RGB", square.size)
    clean.paste(square)
    buffer = io.BytesIO()
    clean.save(buffer, "PNG")
    safe.write("picture.png", buffer.getvalue())
