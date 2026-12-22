"""The phone version: the same encrypted data and bookmark organiser. No network."""
from datetime import date
from pathlib import Path

import toga
from toga.style import Pack

from persona import bookmarks, documents, store, vault

PAGE = 200  # rows shown at once, so very large folders stay quick


def column(*children, **style):
    return toga.Box(children=list(children),
                    style=Pack(direction="column", margin=6, **style))


def row(*children):
    return toga.Box(children=list(children), style=Pack(direction="row", margin=2))


def label(text):
    return toga.Label(text, style=Pack(margin=4))


def button(text, action):
    return toga.Button(text, on_press=action, style=Pack(flex=1, margin=2))


class OfflinePersona(toga.App):
    def startup(self):
        self.data = Path(self.paths.data)
        self.safe = None
        self.main_window = toga.MainWindow(title="Offline Persona")
        self.show_lock()
        self.main_window.show()

    async def warn(self, error):
        await self.main_window.dialog(toga.ErrorDialog("Offline Persona", str(error)))

    def guard(self, action):
        """Wrap a button handler so a problem is shown instead of lost."""
        async def handler(widget, **kwargs):
            try:
                result = action()
                if hasattr(result, "__await__"):
                    await result
            except (ValueError, OSError, KeyError) as error:
                await self.warn(error)
        return handler

    def button(self, text, action):
        return button(text, self.guard(action))

    def show(self, *content):
        self.main_window.content = column(*content, flex=1)

    # Lock screen

    def show_lock(self):
        self.safe = None
        first = not store.Safe.exists(self.data)
        self.passphrase = toga.PasswordInput()
        self.again = toga.PasswordInput()
        content = [label("Offline Persona")]
        if first:
            content += [label(f"Choose a passphrase of {vault.MIN_PASSPHRASE} or more characters."),
                        label("If you forget it, your data is lost.")]
        content += [label("Passphrase"), self.passphrase]
        if first:
            content += [label("Repeat it"), self.again]
        content.append(row(self.button("Create" if first else "Unlock", self.unlock)))
        self.show(*content)

    def unlock(self):
        if store.Safe.exists(self.data):
            self.safe = store.Safe.open(self.data, self.passphrase.value)
        else:
            if self.passphrase.value != self.again.value:
                raise ValueError("passphrases do not match")
            self.safe = store.Safe.create(self.data, self.passphrase.value)
        self.book = bookmarks.Bookmarks(self.safe)
        self.folder, self.cut = bookmarks.ROOT, None
        self.show_home()

    def menu(self):
        return column(row(self.button("Home", self.show_home),
                          self.button("Age check", self.show_age)),
                      row(self.button("Bookmarks", self.show_bookmarks),
                          self.button("Lock", self.show_lock)))

    # Home

    def show_home(self):
        profile = store.load_profile(self.safe)
        self.name = toga.TextInput(value=profile["name"], placeholder="Your name")
        self.bio = toga.MultilineTextInput(value=profile["bio"], style=Pack(flex=1))
        content = [self.menu(), label("Your name"), self.name]
        picture = self.safe.read("picture.png")
        if picture:
            content.append(toga.ImageView(toga.Image(picture),
                                          style=Pack(height=160, width=160)))
        content += [row(self.button("Choose picture", self.choose_picture)),
                    label("About you (stays on this phone)"), self.bio,
                    row(self.button("Save", self.save_profile))]
        self.show(*content)

    def save_profile(self):
        store.save_profile(self.safe, self.name.value, self.bio.value)

    async def choose_picture(self):
        self.save_profile()
        path = await self.pick()
        if path:
            try:
                store.set_picture(self.safe, path)
            finally:
                path.unlink()
            self.show_home()

    async def pick(self):
        from . import files
        return await files.pick(self, Path(self.paths.cache))

    async def send(self, source, name):
        from . import files
        return await files.save(self, source, name)

    # Age check

    def show_age(self):
        path = self.data / "age.vault"
        content = [self.menu(), label("Experimental and self-declared."),
                   label("Services cannot rely on this.")]
        if path.exists():
            content.append(label("An age record is saved on this phone."))
        else:
            self.born = toga.TextInput(placeholder="YYYY-MM-DD")
            self.first_secret, self.second_secret = toga.PasswordInput(), toga.PasswordInput()
            content += [label("Birthdate on your document"), self.born,
                        label("New passphrase for the age record"), self.first_secret,
                        label("Repeat it"), self.second_secret,
                        row(self.button("Check my age", self.check_age))]
        self.show(*content)

    def check_age(self):
        born = date.fromisoformat(self.born.value.strip())
        if not documents.is_adult(born, date.today()):
            raise ValueError("this birthdate is not an adult's; nothing was saved")
        if self.first_secret.value != self.second_secret.value:
            raise ValueError("passphrases do not match")
        vault.create(self.data / "age.vault", self.first_secret.value, "typed")
        self.show_age()

    # Bookmarks

    def show_bookmarks(self):
        self.query = toga.TextInput(placeholder="Search", style=Pack(flex=1))
        self.where = label("")
        self.listing = toga.DetailedList(
            accessors=("title", "subtitle", "icon"), primary_action=None,
            secondary_action=None, on_select=self.guard(self.opened), style=Pack(flex=1))
        self.selected = None
        self.page = 0
        self.show(
            self.menu(),
            row(self.query, self.button("Find", self.find)),
            self.where,
            self.listing,
            row(self.button("Back", self.back), self.button("Open folder", self.enter),
                self.button("More", self.more)),
            row(self.button("Import", self.import_file), self.button("Export", self.export_file),
                self.button("New", self.new_item)),
            row(self.button("Edit", self.edit), self.button("Delete", self.delete),
                self.button("Cut", self.do_cut), self.button("Paste", self.paste)),
            row(self.button("Up", lambda: self.shift(-1)),
                self.button("Down", lambda: self.shift(1))),
        )
        self.refresh()

    def keys(self):
        query = self.query.value.strip()
        return self.book.search(query) if query else self.book.nodes[self.folder]["children"]

    def refresh(self):
        keys = self.keys()
        if self.page * PAGE >= len(keys):
            self.page = 0
        self.shown = keys[self.page * PAGE:(self.page + 1) * PAGE]
        rows = []
        for key in self.shown:
            node = self.book.nodes[key]
            folder = node["type"] == "folder"
            rows.append({"title": ("\U0001F4C1 " if folder else "") + node["title"],
                         "subtitle": f"{len(node['children'])} items" if folder
                         else node.get("url", ""), "icon": None})
        self.listing.data = rows
        self.selected = None
        self.where.text = self.book.trail(self.folder) if len(keys) <= PAGE else (
            f"{self.book.trail(self.folder)} ({self.page * PAGE + 1}-"
            f"{self.page * PAGE + len(self.shown)} of {len(keys)})")

    def opened(self):
        chosen = self.listing.selection
        if chosen is not None:
            self.selected = self.shown[self.listing.data.index(chosen)]

    def chosen(self):
        if self.selected not in self.book.nodes:
            raise ValueError("tap a bookmark or folder first")
        return self.selected

    def find(self):
        self.page = 0
        self.refresh()

    def more(self):
        self.page += 1
        self.refresh()

    def enter(self):
        key = self.chosen()
        if self.book.nodes[key]["type"] != "folder":
            raise ValueError("that is not a folder")
        self.folder, self.query.value, self.page = key, "", 0
        self.refresh()

    def back(self):
        if self.query.value:
            self.query.value = ""
        else:
            self.folder = self.book.nodes[self.folder]["parent"] or bookmarks.ROOT
        self.page = 0
        self.refresh()

    def changed(self):
        self.book.save()
        self.refresh()

    async def import_file(self):
        path = await self.pick()
        if not path:
            return
        try:
            count = self.book.import_file(path)
        finally:
            path.unlink()
        self.changed()
        await self.main_window.dialog(toga.InfoDialog("Imported", f"{count} bookmarks."))

    async def export_file(self):
        folder = Path(self.paths.cache)
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / "bookmarks.html"
        self.book.export_html(temporary)
        try:
            if await self.send(temporary, "bookmarks.html"):
                await self.main_window.dialog(toga.InfoDialog(
                    "Exported", "The exported file is not encrypted."))
        finally:
            temporary.unlink()

    def new_item(self):
        self.show_form(None)

    def edit(self):
        self.show_form(self.chosen())

    def show_form(self, key):
        node = self.book.nodes[key] if key else {"title": "", "url": "", "type": None}
        title = toga.TextInput(value=node["title"], placeholder="Name")
        address = toga.TextInput(value=node.get("url", ""),
                                 placeholder="Address (leave empty for a folder)")

        def save():
            if not title.value and not address.value:
                raise ValueError("give it a name")
            if key:
                node["title"] = title.value
                if node["type"] == "link":
                    node["url"] = address.value
            elif address.value:
                self.book.add(self.folder, "link", title.value or address.value, address.value)
            else:
                self.book.add(self.folder, "folder", title.value)
            self.book.save()
            self.show_bookmarks()

        content = [label("Name"), title]
        if node["type"] != "folder":
            content += [label("Address"), address]
        content.append(row(self.button("Save", save), self.button("Cancel", self.show_bookmarks)))
        self.show(*content)

    async def delete(self):
        key = self.chosen()
        inside = sum(1 for _ in self.book.walk(key))
        warning = f" and the {inside} items inside it" if inside else ""
        question = f"Delete {self.book.nodes[key]['title']!r}{warning}?"
        if await self.main_window.dialog(toga.ConfirmDialog("Delete", question)):
            self.book.delete(key)
            self.changed()

    async def do_cut(self):
        self.cut = self.chosen()
        await self.main_window.dialog(toga.InfoDialog(
            "Cut", "Open the folder to move it into, then press Paste."))

    def paste(self):
        if self.cut not in self.book.nodes:
            raise ValueError("cut something first")
        self.book.move(self.cut, self.folder)
        self.cut, self.query.value = None, ""
        self.changed()

    def shift(self, step):
        self.book.shift(self.chosen(), step)
        self.changed()


def main():
    return OfflinePersona("Offline Persona", "io.github.thestylewithin.offlinepersona")
