"""Android's own file chooser. The app only ever sees the file you pick."""
import asyncio
from pathlib import Path

from java import jclass

_RESULT_OK = -1


def _intent(action: str):
    intent = jclass("android.content.Intent")(action)
    intent.addCategory("android.intent.category.OPENABLE")
    intent.setType("*/*")
    return intent


async def _choose(app, intent):
    """Return the chosen file's address, or None if the chooser was closed."""
    future = asyncio.get_running_loop().create_future()

    def done(result, data):
        chosen = data.getData() if result == _RESULT_OK and data is not None else None
        future.set_result(chosen)

    app._impl.start_activity(intent, on_complete=done)
    return await future


def _display_name(resolver, uri) -> str:
    cursor = resolver.query(uri, None, None, None, None)
    try:
        if cursor is not None and cursor.moveToFirst():
            column = cursor.getColumnIndex("_display_name")
            if column >= 0:
                return Path(str(cursor.getString(column))).name or "file"
    finally:
        if cursor is not None:
            cursor.close()
    return "file"


async def pick(app, folder: Path):
    """Copy the chosen file into the app's private folder and return its path."""
    uri = await _choose(app, _intent("android.intent.action.OPEN_DOCUMENT"))
    if uri is None:
        return None
    resolver = app._impl.native.getContentResolver()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / _display_name(resolver, uri)
    option = jclass("java.nio.file.StandardCopyOption").REPLACE_EXISTING
    stream = resolver.openInputStream(uri)
    try:
        jclass("java.nio.file.Files").copy(
            stream, jclass("java.io.File")(str(target)).toPath(), option)
    finally:
        stream.close()
    return target


async def save(app, source: Path, name: str) -> bool:
    """Write a copy of source wherever the user chooses."""
    intent = _intent("android.intent.action.CREATE_DOCUMENT")
    intent.putExtra("android.intent.extra.TITLE", name)
    uri = await _choose(app, intent)
    if uri is None:
        return False
    stream = app._impl.native.getContentResolver().openOutputStream(uri, "wt")
    try:
        jclass("java.nio.file.Files").copy(
            jclass("java.io.File")(str(source)).toPath(), stream)
    finally:
        stream.close()
    return True
