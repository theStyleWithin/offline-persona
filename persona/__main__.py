import argparse
import getpass
import json
import sys
from datetime import date
from pathlib import Path

from . import chip, documents, passport, protocol, scan, store, vault
from .documents import DocumentError

DOCUMENTS = ("passport", "id-card", "driving-licence", "other")


def read_birthdate(args, today: date):
    """Return (birthdate, how it was read)."""
    if args.chip or args.chip_files:
        return read_chip(args, today), "passport-chip"
    if args.csca:
        raise DocumentError("--csca only applies with --chip or --chip-files")
    if args.document in ("passport", "id-card"):
        if args.image:
            return documents.birthdate_from_mrz(scan.read_text(args.image, mrz=True), today), "mrz"
        print("Type the machine readable lines (the ones full of <<<), then a blank line:")
        return documents.birthdate_from_mrz("\n".join(iter(input, "")), today), "mrz-typed"
    if args.document == "driving-licence" and args.image:
        try:
            return documents.birthdate_from_aamva(scan.read_barcode(args.image)), "barcode"
        except DocumentError as error:
            print(f"No licence barcode ({error}). Reading the printed text instead.")
    born = date.fromisoformat(input("Birthdate on the document (YYYY-MM-DD): ").strip())
    if not args.image:
        return born, "typed"
    if not documents.date_appears_in(born, scan.read_text(args.image)):
        raise DocumentError("that date was not found in the picture")
    return born, "printed-text"


def read_chip(args, today: date) -> date:
    if args.document != "passport":
        raise DocumentError("chip checking is only supported for passports")
    if not args.csca:
        raise DocumentError("give --csca, the issuing authorities' certificates")
    if args.chip_files:
        dg1, sod = (path.read_bytes() for path in args.chip_files)
    else:
        line = input("Type the second <<< line of the photo page: ")
        print("Hold the passport on the reader...")
        dg1, sod = chip.read_passport(line)
    born = passport.birthdate_from_chip(dg1, sod, args.csca, today)
    print("Government signature on the chip data checked on this computer.")
    return born


def enroll(args) -> None:
    today = date.today()
    born, method = read_birthdate(args, today)
    if not documents.is_adult(born, today):
        raise DocumentError("this document does not show an adult; nothing was saved")
    passphrase = getpass.getpass("New passphrase for the vault: ")
    if passphrase != getpass.getpass("Repeat it: "):
        raise vault.VaultError("passphrases do not match")
    vault.create(args.vault, passphrase, method)
    print(f"Saved {args.vault}. No birthdate, name or picture was stored.")
    print("You can now delete your scan of the document; this app does not delete it for you.")


def approve(args) -> None:
    request = json.loads(args.request.read_text())
    print(f"{request['service']!r} asks: are you over 18?")
    print("It will receive: yes, marked self-declared, and a key used only for that service.")
    if input("Send? [y/N] ").strip().lower() != "y":
        return
    record = vault.open_vault(args.vault, getpass.getpass("Vault passphrase: "))
    print(json.dumps(protocol.answer(request, record)))


def demo(args) -> None:
    record = vault.open_vault(args.vault, getpass.getpass("Vault passphrase: "))
    for label, lenient in (("Service that accepts self-declared age", True),
                           ("Service that requires real verification", False)):
        verifier = protocol.Verifier("demo-chat.example", accept_self_declared=lenient)
        try:
            verifier.verify(protocol.answer(verifier.challenge(), record))
            print(f"{label}: accepted")
        except protocol.Rejected as error:
            print(f"{label}: rejected ({error})")


def run_app(args) -> None:
    from .app import App  # imported here so the other commands work without Tk

    App(vault_path=args.vault).mainloop()


def self_test(args) -> None:
    """Used when building packages: open the window once, with throwaway data."""
    import tempfile

    from PIL import ImageTk  # noqa: F401  (checks the pieces a package must include)

    from .app import App

    with tempfile.TemporaryDirectory() as folder:
        app = App(folder=Path(folder) / "data", vault_path=Path(folder) / "vault")
        app.unlock(store.Safe.create(app.folder, "self test passphrase"))
        app.update()
        app.destroy()
    print("self-test passed")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="persona", description="Offline age check prototype")
    parser.add_argument("--vault", type=Path, default=Path.home() / ".offline-persona.vault")
    commands = parser.add_subparsers()
    parser.set_defaults(run=run_app)  # no command: open the window
    p = commands.add_parser("enroll", help="check a document once")
    p.add_argument("document", choices=DOCUMENTS)
    p.add_argument("--image", type=Path, help="picture or scan of the document")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--chip", action="store_true", help="read a passport on an NFC reader")
    source.add_argument("--chip-files", nargs=2, type=Path, metavar=("DG1", "SOD"),
                        help="chip files already read by another tool")
    p.add_argument("--csca", type=Path, help="PEM file of trusted country signing certificates")
    p.set_defaults(run=enroll)
    p = commands.add_parser("approve", help="answer a service's request")
    p.add_argument("request", type=Path)
    p.set_defaults(run=approve)
    commands.add_parser("demo", help="try a pretend service").set_defaults(run=demo)
    commands.add_parser("app", help="open the window").set_defaults(run=run_app)
    commands.add_parser("self-test", help="check this installation").set_defaults(run=self_test)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (ValueError, OSError, KeyError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
