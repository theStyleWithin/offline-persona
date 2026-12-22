"""The window: a plain home page, age verification and bookmarks. No network use."""
import base64
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import bookmarks, chip, documents, passport, scan, store, vault

PAGES = ("Home", "Age verification", "Bookmarks")
DOCUMENTS = ("Passport with chip", "Passport or ID card", "US/Canada driving licence",
             "Other document")


class App(tk.Tk):
    def __init__(self, folder: Path = None, vault_path: Path = None):
        super().__init__()
        self.folder = folder or store.default_folder()
        self.vault_path = vault_path or Path.home() / ".offline-persona.vault"
        self.title("Offline Persona")
        self.geometry("1000x680")
        self.minsize(760, 520)

        self.safe, self.pages, self.screen = None, {}, None
        self.show_lock()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def new_screen(self) -> ttk.Frame:
        if self.screen:
            self.screen.destroy()
        self.screen = ttk.Frame(self)
        self.screen.pack(fill="both", expand=True)
        return self.screen

    def show_lock(self) -> None:
        LockPage(self.new_screen(), self).place(relx=0.5, rely=0.4, anchor="center")

    def unlock(self, safe: store.Safe) -> None:
        self.safe = safe
        screen = self.new_screen()
        side = ttk.Frame(screen, padding=8)
        side.pack(side="left", fill="y")
        body = ttk.Frame(screen, padding=12)
        body.pack(side="left", fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        self.pages = {}
        for name, page in zip(PAGES, (HomePage, AgePage, BookmarkPage)):
            self.pages[name] = page(body, self)
            self.pages[name].grid(row=0, column=0, sticky="nsew")
            ttk.Button(side, text=name, width=18, command=lambda n=name: self.show(n)
                       ).pack(pady=2)
        ttk.Button(side, text="Lock", width=18, command=self.lock).pack(side="bottom")
        self.show("Home")

    def lock(self) -> None:
        """Save, then drop the key and everything on screen."""
        self.pages["Home"].save()
        self.safe, self.pages = None, {}
        self.show_lock()

    def show(self, name: str) -> None:
        self.pages[name].tkraise()

    def close(self) -> None:
        if self.safe:
            self.pages["Home"].save()
        self.destroy()

    def report_callback_exception(self, kind, error, trace):
        messagebox.showerror("Offline Persona", str(error))


class LockPage(ttk.Frame):
    """Asks for the passphrase, or for a new one the first time."""

    def __init__(self, parent, app: App):
        super().__init__(parent)
        self.app = app
        self.first = not store.Safe.exists(app.folder)
        self.passphrase, self.again = tk.StringVar(), tk.StringVar()
        ttk.Label(self, text="Offline Persona", font=("TkDefaultFont", 18)).pack(pady=(0, 12))
        if self.first:
            ttk.Label(self, wraplength=420, justify="center", text=(
                f"Choose a passphrase of at least {vault.MIN_PASSPHRASE} characters. It encrypts "
                "your profile and bookmarks. If you forget it, they cannot be recovered."
            )).pack(pady=(0, 10))
        fields = [("Passphrase", self.passphrase)]
        if self.first:
            fields.append(("Repeat it", self.again))
        for label, variable in fields:
            ttk.Label(self, text=label).pack()
            box = ttk.Entry(self, textvariable=variable, show="*", width=32)
            box.pack(pady=(0, 8))
            box.bind("<Return>", lambda _: self.go())
            if variable is self.passphrase:
                box.focus_set()
        ttk.Button(self, text="Create" if self.first else "Unlock", command=self.go).pack()

    def go(self) -> None:
        if self.first:
            if self.passphrase.get() != self.again.get():
                raise ValueError("passphrases do not match")
            safe = store.Safe.create(self.app.folder, self.passphrase.get())
        else:
            safe = store.Safe.open(self.app.folder, self.passphrase.get())
        self.app.unlock(safe)


class HomePage(ttk.Frame):
    def __init__(self, parent, app: App):
        super().__init__(parent)
        self.app = app
        profile = store.load_profile(app.safe)

        self.name = tk.StringVar(value=profile["name"])
        ttk.Label(self, text="Your name").pack()
        ttk.Entry(self, textvariable=self.name, justify="center", width=32,
                  font=("TkDefaultFont", 18)).pack(pady=(2, 12))

        self.canvas = tk.Canvas(self, width=store.PICTURE_SIZE // 2 + 40,
                                height=store.PICTURE_SIZE // 2 + 40, highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<Button-1>", lambda _: self.choose_picture())
        ttk.Button(self, text="Choose picture", command=self.choose_picture).pack(pady=6)
        self.picture = None
        self.draw_picture()

        ttk.Label(self, text="About you (stays on this computer)").pack(pady=(12, 2))
        self.bio = tk.Text(self, width=60, height=10, wrap="word", undo=True)
        self.bio.insert("1.0", profile["bio"])
        self.bio.pack(fill="both", expand=True)

        self.status = tk.StringVar()
        ttk.Button(self, text="Save", command=self.save).pack(pady=(8, 0))
        ttk.Label(self, textvariable=self.status).pack()

    def draw_picture(self) -> None:
        self.canvas.delete("all")
        picture = self.app.safe.read("picture.png")
        side = store.PICTURE_SIZE // 2 + 40
        if picture:
            self.picture = tk.PhotoImage(master=self, data=base64.b64encode(picture)).subsample(2)
            self.canvas.create_image(side // 2, side // 2, image=self.picture)
        else:
            self.canvas.create_rectangle(20, 20, side - 20, side - 20, dash=(4, 4))
            self.canvas.create_text(side // 2, side // 2, text="No picture")

    def choose_picture(self) -> None:
        chosen = filedialog.askopenfilename(
            filetypes=[("Pictures", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("All files", "*")])
        if chosen:
            store.set_picture(self.app.safe, Path(chosen))
            self.draw_picture()

    def save(self) -> None:
        store.save_profile(self.app.safe, self.name.get(), self.bio.get("1.0", "end-1c"))
        self.status.set("Saved")
        self.after(2000, self.status.set, "")


class AgePage(ttk.Frame):
    def __init__(self, parent, app: App):
        super().__init__(parent)
        self.app = app
        ttk.Label(self, text="Age verification", font=("TkDefaultFont", 16)).grid(
            row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(self, wraplength=640, text=(
            "Experimental. Your document is checked on this computer. Other services "
            "would only see this as self-declared.")).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(4, 12))

        self.kind = tk.StringVar(value=DOCUMENTS[1])
        self.image, self.certificates = tk.StringVar(), tk.StringVar()
        self.birthdate, self.line = tk.StringVar(), tk.StringVar()
        self.passphrase, self.again = tk.StringVar(), tk.StringVar()

        def row(number, label, widget, browse=None):
            ttk.Label(self, text=label).grid(row=number, column=0, sticky="w", pady=3, padx=(0, 8))
            widget.grid(row=number, column=1, sticky="ew")
            if browse:
                ttk.Button(self, text="Browse", command=lambda: self.browse(browse)).grid(
                    row=number, column=2, padx=4)

        def entry(variable, **options):
            return ttk.Entry(self, textvariable=variable, **options)

        row(2, "Document", ttk.Combobox(self, textvariable=self.kind, values=DOCUMENTS,
                                        state="readonly"))
        row(3, "Picture of the document", entry(self.image), self.image)
        row(4, "Birthdate (other documents)", entry(self.birthdate))
        row(5, "Second <<< line (chip)", entry(self.line))
        row(6, "Country certificates (chip)", entry(self.certificates), self.certificates)
        row(7, "New passphrase", entry(self.passphrase, show="*"))
        row(8, "Repeat passphrase", entry(self.again, show="*"))
        self.columnconfigure(1, weight=1)
        ttk.Button(self, text="Check my age", command=self.check).grid(row=9, column=1, pady=12)
        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, wraplength=640).grid(
            row=10, column=0, columnspan=3, sticky="w")
        self.refresh()

    def refresh(self) -> None:
        if self.app.vault_path.exists():
            self.status.set(f"An age record is saved at {self.app.vault_path}")
        else:
            self.status.set("No age record yet. Birthdates are written YYYY-MM-DD.")

    def browse(self, variable) -> None:
        chosen = filedialog.askopenfilename()
        if chosen:
            variable.set(chosen)

    def read_birthdate(self, today: date):
        kind, image = self.kind.get(), self.image.get().strip()
        if kind == DOCUMENTS[0]:
            if not self.certificates.get():
                raise ValueError("choose the country certificates file")
            dg1, sod = chip.read_passport(self.line.get())
            return passport.birthdate_from_chip(
                dg1, sod, Path(self.certificates.get()), today), "passport-chip"
        if kind == DOCUMENTS[3]:
            born = date.fromisoformat(self.birthdate.get().strip())
            if not image:
                return born, "typed"
            if not documents.date_appears_in(born, scan.read_text(image)):
                raise ValueError("that date was not found in the picture")
            return born, "printed-text"
        if not image:
            raise ValueError("choose a picture of the document")
        if kind == DOCUMENTS[1]:
            return documents.birthdate_from_mrz(scan.read_text(image, mrz=True), today), "mrz"
        return documents.birthdate_from_aamva(scan.read_barcode(image)), "barcode"

    def check(self) -> None:
        if self.app.vault_path.exists():
            raise ValueError("an age record already exists; move or delete it first")
        if self.passphrase.get() != self.again.get():
            raise ValueError("passphrases do not match")
        today = date.today()
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            born, method = self.read_birthdate(today)
        finally:
            self.configure(cursor="")
        if not documents.is_adult(born, today):
            raise ValueError("this document does not show an adult; nothing was saved")
        vault.create(self.app.vault_path, self.passphrase.get(), method)
        for variable in (self.image, self.birthdate, self.line, self.passphrase, self.again):
            variable.set("")
        self.status.set("Saved. No birthdate was kept. You can now delete your picture of the "
                        "document.")


class BookmarkPage(ttk.Frame):
    def __init__(self, parent, app: App):
        super().__init__(parent)
        self.book = bookmarks.Bookmarks(app.safe)
        self.cut = None

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        for label, command in (("Import", self.import_file), ("Export", self.export_file),
                               ("New folder", self.new_folder), ("New bookmark", self.new_link),
                               ("Edit", self.edit), ("Delete", self.delete),
                               ("Cut", self.do_cut), ("Paste", self.paste),
                               ("Up", lambda: self.shift(-1)), ("Down", lambda: self.shift(1))):
            ttk.Button(bar, text=label, command=command, width=0).pack(side="left", padx=1)

        find = ttk.Frame(self)
        find.pack(fill="x", pady=6)
        ttk.Label(find, text="Search").pack(side="left")
        self.query = tk.StringVar()
        ttk.Entry(find, textvariable=self.query).pack(side="left", fill="x", expand=True, padx=6)
        self.query.trace_add("write", lambda *_: self.reload())

        holder = ttk.Frame(self)
        holder.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(holder, columns=("url",), selectmode="browse")
        self.tree.heading("#0", text="Name")
        self.tree.heading("url", text="Address")
        self.tree.column("#0", width=420, stretch=False)
        self.tree.column("url", width=700, stretch=False)
        down = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        across = ttk.Scrollbar(holder, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewOpen>>", lambda _: self.fill(self.tree.focus()))
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.show_trail())

        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, wraplength=780).pack(fill="x", pady=(4, 0))
        self.reload()

    # Folders are only filled when opened, so large collections stay quick.
    def insert(self, parent: str, key: str) -> None:
        node = self.book.nodes[key]
        folder = node["type"] == "folder"
        name = ("\U0001F4C1 " if folder else "") + (node["title"] or node.get("url", ""))
        self.tree.insert(parent, "end", iid=key, text=name, values=(node.get("url", ""),))
        if folder and node["children"] and not self.query.get():
            self.tree.insert(key, "end", iid=f"wait-{key}")

    def fill(self, key: str) -> None:
        if self.tree.exists(f"wait-{key}"):
            self.tree.delete(f"wait-{key}")
            for child in self.book.nodes[key]["children"]:
                self.insert(key, child)

    def reload(self, select: str = None) -> None:
        self.tree.delete(*self.tree.get_children())
        query = self.query.get().strip()
        for key in (self.book.search(query) if query else self.book.nodes[bookmarks.ROOT]["children"]):
            self.insert("", key)
        if select in self.book.nodes and select != bookmarks.ROOT:
            self.reveal(select)

    def reveal(self, key: str) -> None:
        path = []
        while key != bookmarks.ROOT:
            path.append(key)
            key = self.book.nodes[key]["parent"]
        for step in reversed(path[1:]):
            if self.tree.exists(step):
                self.fill(step)
                self.tree.item(step, open=True)
        if path and self.tree.exists(path[0]):
            self.tree.selection_set(path[0])
            self.tree.focus(path[0])
            self.tree.see(path[0])

    def selected(self) -> str:
        chosen = self.tree.selection()
        if not chosen or chosen[0] not in self.book.nodes:
            raise ValueError("select a bookmark or folder first")
        return chosen[0]

    def target_folder(self) -> str:
        """The selected folder, or the folder holding the selected bookmark."""
        chosen = self.tree.selection()
        if not chosen or chosen[0] not in self.book.nodes:
            return bookmarks.ROOT
        node = self.book.nodes[chosen[0]]
        return chosen[0] if node["type"] == "folder" else node["parent"]

    def changed(self, select: str = None) -> None:
        self.book.save()
        self.reload(select)

    def show_trail(self) -> None:
        chosen = self.tree.selection()
        if chosen and chosen[0] in self.book.nodes:
            self.status.set(self.book.trail(chosen[0]))

    def import_file(self) -> None:
        chosen = filedialog.askopenfilename(
            filetypes=[("All files", "*"), ("Exported bookmarks", "*.html *.htm")])
        if chosen:
            count = self.book.import_file(Path(chosen))
            self.changed()
            self.status.set(f"Imported {count} bookmarks.")

    def export_file(self) -> None:
        chosen = filedialog.asksaveasfilename(defaultextension=".html",
                                              initialfile="bookmarks.html")
        if chosen:
            self.book.export_html(Path(chosen))
            self.status.set(f"Exported to {chosen}. That file is not encrypted.")

    def new_folder(self) -> None:
        title = simpledialog.askstring("New folder", "Folder name:")
        if title:
            self.changed(self.book.add(self.target_folder(), "folder", title))

    def new_link(self) -> None:
        url = simpledialog.askstring("New bookmark", "Address:")
        if url:
            title = simpledialog.askstring("New bookmark", "Name:") or url
            self.changed(self.book.add(self.target_folder(), "link", title, url))

    def edit(self) -> None:
        key = self.selected()
        node = self.book.nodes[key]
        title = simpledialog.askstring("Edit", "Name:", initialvalue=node["title"])
        if title is None:
            return
        node["title"] = title
        if node["type"] == "link":
            url = simpledialog.askstring("Edit", "Address:", initialvalue=node.get("url", ""))
            if url is not None:
                node["url"] = url
        self.changed(key)

    def delete(self) -> None:
        key = self.selected()
        inside = sum(1 for _ in self.book.walk(key))
        warning = f" and the {inside} items inside it" if inside else ""
        if messagebox.askyesno("Delete", f"Delete {self.book.nodes[key]['title']!r}{warning}?"):
            self.book.delete(key)
            self.changed()

    def do_cut(self) -> None:
        self.cut = self.selected()
        self.status.set("Now select the folder to move it into, then press Paste. "
                        "With nothing selected it goes to the top.")
        self.tree.selection_set(())

    def paste(self) -> None:
        if self.cut not in self.book.nodes:
            raise ValueError("cut something first")
        key = self.cut
        self.book.move(key, self.target_folder())
        self.cut = None
        self.changed(key)

    def shift(self, step: int) -> None:
        key = self.selected()
        self.book.shift(key, step)
        self.changed(key)


def main() -> None:
    App().mainloop()
