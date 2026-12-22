"""Runs the phone screens against Toga's stand-in backend, without a phone."""
import asyncio
import os
import sys
from pathlib import Path

import pytest

os.environ["TOGA_BACKEND"] = "toga_dummy"
sys.path[:0] = [str(Path(__file__).parents[1] / "src"), str(Path(__file__).parents[2])]
pytest.importorskip("toga_dummy")

from offlinepersona.app import PAGE, main  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    import toga

    monkeypatch.setattr(toga.paths.Paths, "data", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(toga.paths.Paths, "cache", property(lambda self: tmp_path / "cache"))
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    window = main()
    window.passphrase.value = window.again.value = "correct horse"
    window.unlock()
    window.run = loop.run_until_complete
    yield window
    loop.close()


def test_profile_and_lock(app):
    app.name.value, app.bio.value = "Sam", "hello"
    app.save_profile()
    app.show_lock()
    assert app.safe is None
    app.passphrase.value = "wrong horse"
    with pytest.raises(ValueError):
        app.unlock()
    app.passphrase.value = "correct horse"
    app.unlock()
    assert (app.name.value, app.bio.value) == ("Sam", "hello")


def test_import_browse_and_move(app, tmp_path):
    async def pick():
        path = tmp_path / "export.html"
        path.write_text('<DL><DT><H3>News</H3><DL><DT><A HREF="https://a.example">A</A></DL></DL>')
        return path

    async def dialog(_):
        return True

    app.pick, app.main_window.dialog = pick, dialog
    app.show_bookmarks()
    app.run(app.import_file())
    assert not (tmp_path / "export.html").exists()
    app.selected = app.shown[0]
    app.enter()
    app.selected = app.shown[0]  # News
    app.enter()
    link = app.shown[0]
    assert app.book.trail(link).endswith("News > A")
    app.selected = link
    app.run(app.do_cut())
    app.back()
    app.paste()
    assert link in app.shown
    app.selected = link
    app.run(app.delete())
    assert link not in app.book.nodes


def test_large_folder_is_paged(app):
    for number in range(PAGE + 5):
        app.book.add("0", "link", str(number), "https://x.example")
    app.show_bookmarks()
    assert len(app.shown) == PAGE
    app.more()
    assert len(app.shown) == 5 and "of 205" in app.where.text


def test_age_check(app):
    app.show_age()
    app.born.value = "1990-01-01"
    app.first_secret.value = app.second_secret.value = "correct horse"
    app.check_age()
    assert (app.data / "age.vault").exists()
