import pytest

from persona import store
from persona.bookmarks import ROOT, Bookmarks

EXPORT = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<H1>Bookmarks</H1>
<DL><p>
    <DT><H3 ADD_DATE="1" PERSONAL_TOOLBAR_FOLDER="true">Bar</H3>
    <DL><p>
        <DT><A HREF="https://a.example/?q=1&amp;r=2" ADD_DATE="2" ICON="data:x">A &amp; B</A>
        <DD>a note
        <HR>
        <DT><H3>Empty</H3>
        <DL><p>
        </DL><p>
    </DL><p>
    <DT><A HREF="javascript:alert(1)">script</A>
</DL><p>
"""


def shape(book, start):
    return [(d, book.nodes[k]["type"], book.nodes[k]["title"], book.nodes[k].get("url"),
             book.nodes[k].get("note"), book.nodes[k].get("attrs")) for k, d in book.walk(start)]


def imported(tmp_path, text, name="b"):
    source = tmp_path / f"{name}.html"
    source.write_text(text, encoding="utf-8")
    book = Bookmarks(tmp_path / f"{name}.json")
    book.import_html(source)
    return book, book.nodes[ROOT]["children"][0]


def test_import_keeps_structure(tmp_path):
    book, top = imported(tmp_path, EXPORT)
    assert [(d, t, n) for d, t, n, *_ in shape(book, top)] == [
        (0, "folder", "Bar"), (1, "link", "A & B"), (1, "separator", "----------"),
        (1, "folder", "Empty"), (0, "link", "script")]
    link = book.search("a & b")[0]
    assert book.nodes[link]["url"] == "https://a.example/?q=1&r=2"
    assert book.nodes[link]["note"] == "a note"
    assert book.openable(link) and not book.openable(book.search("script")[0])


def test_export_round_trip(tmp_path):
    book, top = imported(tmp_path, EXPORT)
    out = tmp_path / "out.html"
    book.export_html(out)
    again, top2 = imported(tmp_path, out.read_text(), "again")
    wrapper = again.nodes[top2]["children"][0]
    assert shape(again, wrapper) == shape(book, top)


def test_very_deep_folders_survive(tmp_path):
    depth = 5000
    text = ("<DL>" + "<DT><H3>f</H3><DL>" * depth + '<DT><A HREF="https://x.example">end</A>'
            + "</DL>" * (depth + 1))
    book, _ = imported(tmp_path, text)
    book.save()
    reopened = Bookmarks(book.path)
    leaf = reopened.search("end")[0]
    assert reopened.trail(leaf).count(" > ") == depth + 2
    reopened.export_html(tmp_path / "deep.html")
    reopened.delete(reopened.nodes[ROOT]["children"][0])
    assert list(reopened.nodes) == [ROOT]


def test_move_and_reorder(tmp_path):
    book = Bookmarks(tmp_path / "b.json")
    a = book.add(ROOT, "folder", "a")
    b = book.add(a, "folder", "b")
    c = book.add(ROOT, "link", "c", "https://c.example")
    with pytest.raises(ValueError):
        book.move(a, b)
    book.shift(c, -1)
    assert book.nodes[ROOT]["children"] == [c, a]
    book.move(c, b)
    assert book.trail(c) == "Bookmarks > a > b > c"


def test_not_a_bookmark_file(tmp_path):
    with pytest.raises(ValueError):
        imported(tmp_path, "hello")


def test_profile_and_picture(tmp_path):
    from PIL import Image

    folder = tmp_path / "data"
    store.save_profile(folder, "Sam", "hi")
    assert store.load_profile(folder) == {"name": "Sam", "bio": "hi"}
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    Image.new("RGB", (800, 600), "red").save(tmp_path / "p.jpg", exif=exif)
    saved = store.set_picture(folder, tmp_path / "p.jpg")
    assert b"SecretCamera" not in saved.read_bytes()
    with Image.open(saved) as picture:
        assert picture.size == (320, 320)
