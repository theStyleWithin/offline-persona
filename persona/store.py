"""The profile and bookmarks, kept in one folder on this computer.

These files are readable only by your user account but are NOT encrypted.
"""
import json
import os
import tempfile
from pathlib import Path

PICTURE_SIZE = 320


def default_folder() -> Path:
    return Path.home() / ".offline-persona"


def save_json(path: Path, value) -> None:
    """Replace the file in one step, so a crash cannot leave half a file."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(temporary, path)


def load_json(path: Path, default):
    """A damaged file raises ValueError rather than being silently replaced."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def load_profile(folder: Path) -> dict:
    return load_json(folder / "profile.json", {"name": "", "bio": ""})


def save_profile(folder: Path, name: str, bio: str) -> None:
    save_json(folder / "profile.json", {"name": name, "bio": bio})


def set_picture(folder: Path, source: Path) -> Path:
    """Keep a small copy. Re-saving the pixels drops location and camera details."""
    from PIL import Image, ImageOps

    with Image.open(source) as original:
        upright = ImageOps.exif_transpose(original).convert("RGB")
    square = ImageOps.fit(upright, (PICTURE_SIZE, PICTURE_SIZE))
    clean = Image.new("RGB", square.size)
    clean.paste(square)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / "picture.png"
    clean.save(target)
    os.chmod(target, 0o600)
    return target
