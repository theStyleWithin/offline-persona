import pytest

tk = pytest.importorskip("tkinter")


@pytest.fixture
def app(tmp_path):
    from persona.app import App

    try:
        window = App(folder=tmp_path / "data", vault_path=tmp_path / "vault")
    except tk.TclError:
        pytest.skip("no display")
    yield window
    window.destroy()


def test_profile_saved(app):
    home = app.pages["Home"]
    home.name.set("Sam")
    home.bio.insert("1.0", "hello")
    home.save()
    assert "hello" in (app.folder / "profile.json").read_text()


def test_folders_fill_when_opened(app):
    page = app.pages["Bookmarks"]
    folder = page.book.add("0", "folder", "a")
    inner = page.book.add(folder, "folder", "b")
    link = page.book.add(inner, "link", "c", "https://c.example")
    page.reload()
    assert not page.tree.exists(link)
    page.reload(select=link)
    assert page.selected() == link


def test_age_check(app):
    age = app.pages["Age verification"]
    age.kind.set("Other document")
    age.birthdate.set("1990-01-01")
    age.passphrase.set("correct horse")
    age.again.set("correct horse")
    age.check()
    assert app.vault_path.exists() and age.birthdate.get() == ""
