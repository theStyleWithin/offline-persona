import io

import pytest

from persona import store
from persona.bookmarks import ROOT, Bookmarks


def safe_at(folder):
    if store.Safe.exists(folder):
        return store.Safe.open(folder, "correct horse")
    return store.Safe.create(folder, "correct horse")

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
    book = Bookmarks(safe_at(tmp_path / name))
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
    reopened = Bookmarks(safe_at(book.safe.folder))
    leaf = reopened.search("end")[0]
    assert reopened.trail(leaf).count(" > ") == depth + 2
    reopened.export_html(tmp_path / "deep.html")
    reopened.delete(reopened.nodes[ROOT]["children"][0])
    assert list(reopened.nodes) == [ROOT]


def test_move_and_reorder(tmp_path):
    book = Bookmarks(safe_at(tmp_path))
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

    safe = safe_at(tmp_path / "data")
    store.save_profile(safe, "Sam", "secret bio")
    assert store.load_profile(safe) == {"name": "Sam", "bio": "secret bio"}
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    Image.new("RGB", (800, 600), "red").save(tmp_path / "p.jpg", exif=exif)
    store.set_picture(safe, tmp_path / "p.jpg")
    saved = safe.read("picture.png")
    assert b"SecretCamera" not in saved
    with Image.open(io.BytesIO(saved)) as picture:
        assert picture.size == (320, 320)
    on_disk = b"".join(p.read_bytes() for p in safe.folder.iterdir())
    assert b"secret bio" not in on_disk and b"PNG" not in on_disk[:8]


def test_wrong_passphrase_and_tampering(tmp_path):
    safe = safe_at(tmp_path)
    store.save_profile(safe, "Sam", "")
    with pytest.raises(ValueError, match="wrong passphrase"):
        store.Safe.open(tmp_path, "wrong horse")
    with pytest.raises(ValueError, match="already"):
        store.Safe.create(tmp_path, "another one")
    path = tmp_path / "profile.json.enc"
    path.write_bytes(path.read_bytes()[:-1] + bytes([path.read_bytes()[-1] ^ 1]))
    with pytest.raises(ValueError, match="damaged"):
        store.load_profile(safe)


def test_old_unencrypted_files_are_converted(tmp_path):
    (tmp_path / "profile.json").write_text('{"name": "Sam", "bio": "old"}')
    safe = safe_at(tmp_path)
    assert store.load_profile(safe)["bio"] == "old"
    assert not (tmp_path / "profile.json").exists()
    # A different readable file appearing later is neither used nor destroyed.
    (tmp_path / "profile.json").write_text('{"name": "Other", "bio": ""}')
    assert store.load_profile(safe_at(tmp_path))["name"] == "Sam"
    assert (tmp_path / "profile.json").exists()


def test_brave_file(tmp_path):
    source = tmp_path / "Bookmarks"
    source.write_text("""{"checksum": "x", "version": 1, "roots": {
      "bookmark_bar": {"type": "folder", "name": "Bookmarks bar", "children": [
        {"type": "folder", "name": "News", "children": [
          {"type": "url", "name": "Caf\\u00e9", "url": "https://a.example/",
           "date_added": "13300000000000000"}]},
        {"type": "url", "name": "b", "url": "brave://settings/"}]},
      "other": {"type": "folder", "name": "Other bookmarks", "children": []},
      "synced": {"type": "folder", "name": "Mobile", "children": []}}}""", encoding="utf-8")
    book = Bookmarks(safe_at(tmp_path / "data"))
    assert book.import_file(source) == 2
    link = book.search("caf")[0]
    assert book.trail(link) == "Bookmarks > Imported from Bookmarks > Bookmarks bar > News > Caf\u00e9"
    assert book.nodes[link]["attrs"] == {"add_date": "1655526400"}
    source.write_text('{"something": 1}')
    with pytest.raises(ValueError, match="Brave"):
        book.import_file(source)


def test_import_file_reads_html(tmp_path):
    source = tmp_path / "export.html"
    source.write_text(EXPORT, encoding="utf-8")
    assert Bookmarks(safe_at(tmp_path / "data")).import_file(source) == 2
