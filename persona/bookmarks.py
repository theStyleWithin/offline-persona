"""Bookmarks: import and export the HTML file every major browser can produce,
and import the file Brave (like Chrome and Edge) keeps in its profile folder.

Folders are stored as a flat table of nodes, not nested inside each other, and
nothing here recurses, so there is no limit on how deep the folders go.
"""
import html
import json
from html.parser import HTMLParser
from pathlib import Path

from .store import Safe

ROOT = "0"
# Brave counts microseconds from 1601; exported files count seconds from 1970.
_EPOCH_GAP = 11644473600


class Bookmarks:
    def __init__(self, safe: Safe):
        self.safe = safe
        data = safe.read_json("bookmarks.json", None) or {
            "next": 1, "nodes": {ROOT: {"type": "folder", "title": "Bookmarks",
                                        "parent": None, "children": []}}}
        self.nodes, self._next = data["nodes"], data["next"]

    def save(self) -> None:
        self.safe.write_json("bookmarks.json", {"next": self._next, "nodes": self.nodes})

    def add(self, parent: str, kind: str, title: str = "", url: str = "", attrs=None) -> str:
        key = str(self._next)
        self._next += 1
        node = {"type": kind, "title": title, "parent": parent}
        if kind == "folder":
            node["children"] = []
        if url:
            node["url"] = url
        if attrs:
            node["attrs"] = attrs
        self.nodes[key] = node
        self.nodes[parent]["children"].append(key)
        return key

    def walk(self, start: str = ROOT):
        """Every node below start, in order, as (id, depth)."""
        stack = [(child, 0) for child in reversed(self.nodes[start].get("children", []))]
        while stack:
            key, depth = stack.pop()
            yield key, depth
            stack += [(c, depth + 1) for c in reversed(self.nodes[key].get("children", []))]

    def delete(self, key: str) -> None:
        if key == ROOT:
            return
        doomed = [key, *(k for k, _ in self.walk(key))]
        self.nodes[self.nodes[key]["parent"]]["children"].remove(key)
        for k in doomed:
            del self.nodes[k]

    def move(self, key: str, folder: str) -> None:
        if key == ROOT or self.nodes[folder]["type"] != "folder":
            raise ValueError("choose a folder to move into")
        ancestor = folder
        while ancestor is not None:
            if ancestor == key:
                raise ValueError("a folder cannot be moved inside itself")
            ancestor = self.nodes[ancestor]["parent"]
        self.nodes[self.nodes[key]["parent"]]["children"].remove(key)
        self.nodes[folder]["children"].append(key)
        self.nodes[key]["parent"] = folder

    def shift(self, key: str, step: int) -> None:
        """Move up (-1) or down (+1) among its neighbours."""
        if key == ROOT:
            return
        siblings = self.nodes[self.nodes[key]["parent"]]["children"]
        at = siblings.index(key)
        to = max(0, min(len(siblings) - 1, at + step))
        siblings.insert(to, siblings.pop(at))

    def trail(self, key: str) -> str:
        names = []
        while key is not None:
            names.append(self.nodes[key]["title"])
            key = self.nodes[key]["parent"]
        return " > ".join(reversed(names))

    def search(self, text: str, limit: int = 500) -> list:
        wanted = text.casefold()
        found = []
        for key, _ in self.walk():
            node = self.nodes[key]
            if wanted in node["title"].casefold() or wanted in node.get("url", "").casefold():
                found.append(key)
                if len(found) == limit:
                    break
        return found

    def import_file(self, source: Path) -> int:
        """Import either kind of file, whatever it is called."""
        with open(source, "rb") as f:
            start = f.read(64).lstrip(b"\xef\xbb\xbf \t\r\n")
        return (self.import_brave if start.startswith(b"{") else self.import_html)(source)

    def import_brave(self, source: Path) -> int:
        """Add Brave's own Bookmarks file as a new folder. The file is only read."""
        try:
            data = json.loads(Path(source).read_text(encoding="utf-8-sig"))
            roots = [r for r in data["roots"].values()
                     if isinstance(r, dict) and r.get("children")]
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise ValueError("this is not a Brave bookmarks file") from None
        top = self.add(ROOT, "folder", f"Imported from {Path(source).name}")
        count = 0
        stack = [(top, node) for node in reversed(roots)]
        while stack:
            parent, node = stack.pop()
            if not isinstance(node, dict) or node.get("type") not in ("folder", "url"):
                continue
            attrs = {}
            added = str(node.get("date_added", ""))
            if added.isdigit() and int(added) // 1_000_000 > _EPOCH_GAP:
                attrs["add_date"] = str(int(added) // 1_000_000 - _EPOCH_GAP)
            title = str(node.get("name", ""))
            if node["type"] == "url":
                self.add(parent, "link", title, str(node.get("url", "")), attrs)
                count += 1
            else:
                folder = self.add(parent, "folder", title, attrs=attrs)
                stack += [(folder, child) for child in reversed(node.get("children", []))]
        return count

    def import_html(self, source: Path) -> int:
        """Add a browser's export as a new folder. Nothing existing is changed."""
        text = Path(source).read_text(encoding="utf-8-sig", errors="replace")
        if "<dl" not in text.lower():
            raise ValueError("this is not a bookmarks HTML file")
        folder = self.add(ROOT, "folder", f"Imported from {Path(source).name}")
        parser = _Parser(self, folder)
        parser.feed(text)
        parser.close()
        parser.finish()
        return parser.count

    def export_html(self, target: Path) -> None:
        lines = ["<!DOCTYPE NETSCAPE-Bookmark-file-1>",
                 '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
                 "<TITLE>Bookmarks</TITLE>", "<H1>Bookmarks</H1>", "<DL><p>"]
        stack = [(c, 1) for c in reversed(self.nodes[ROOT]["children"])]
        while stack:
            key, depth = stack.pop()
            pad = "    " * min(depth, 40)
            if key is None:
                lines.append(f"{pad}</DL><p>")
                continue
            node = self.nodes[key]
            attrs = "".join(f' {name.upper()}="{html.escape(value or "")}"'
                            for name, value in node.get("attrs", {}).items())
            title = html.escape(node["title"])
            if node["type"] == "separator":
                lines.append(f"{pad}<HR>")
                continue
            if node["type"] == "folder":
                lines.append(f"{pad}<DT><H3{attrs}>{title}</H3>")
            else:
                url = html.escape(node.get("url", ""))
                lines.append(f'{pad}<DT><A HREF="{url}"{attrs}>{title}</A>')
            if node.get("note"):
                lines.append(f"{pad}<DD>{html.escape(node['note'])}")
            if node["type"] == "folder":
                lines.append(f"{pad}<DL><p>")
                stack.append((None, depth))
                stack += [(c, depth + 1) for c in reversed(node["children"])]
        lines.append("</DL><p>")
        Path(target).write_text("\n".join(lines) + "\n", encoding="utf-8")


class _Parser(HTMLParser):
    def __init__(self, book: Bookmarks, folder: str):
        super().__init__(convert_charrefs=True)
        self.book = book
        self.stack = [folder]
        self.pending = None  # a folder heading waiting for its <DL>
        self.last = None  # the node a <DD> note belongs to
        self.target = None  # (node, field) that text goes into
        self.text = []
        self.count = 0

    def finish(self):
        if self.target:
            key, field = self.target
            self.book.nodes[key][field] = "".join(self.text).strip()
            self.target = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "h3", "dd", "hr", "dl", "dt"):
            return
        self.finish()
        attrs = dict(attrs)
        if tag == "a":
            url = attrs.pop("href", "") or ""
            self.last = self.book.add(self.stack[-1], "link", url=url, attrs=attrs)
            self.target = (self.last, "title")
            self.count += 1
        elif tag == "h3":
            self.last = self.pending = self.book.add(self.stack[-1], "folder", attrs=attrs)
            self.target = (self.last, "title")
        elif tag == "dd" and self.last:
            self.target = (self.last, "note")
        elif tag == "hr":
            self.book.add(self.stack[-1], "separator", "----------")
        elif tag == "dl":
            self.stack.append(self.pending or self.stack[-1])
            self.pending = None

    def handle_endtag(self, tag):
        if tag in ("a", "h3", "dl"):
            self.finish()
        if tag == "dl" and len(self.stack) > 1:
            self.stack.pop()

    def handle_data(self, data):
        if self.target:
            self.text.append(data)
