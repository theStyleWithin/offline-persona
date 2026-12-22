# offline-persona
a simple offline bio of your offline and online digital self. Your computer and what you do on it is essentially an extension of yourself.

## Install

The `packages` workflow (under **Actions**) builds these; download them from a
finished run.

| You use | File |
|---|---|
| Any Linux with glibc 2.35 or newer | `.AppImage`: make it executable and run it |
| Debian, Ubuntu, Mint | `.deb` |
| Fedora and relatives | `.rpm` |
| Anything with Flatpak | `.flatpak`: `flatpak install Offline-Persona.flatpak` |
| Arch | [packaging/aur](packaging/aur) |
| Windows | installer or portable `.exe` |
| Android 8 or newer | `.apk` (see below) |

**Android** is a test build signed with a throwaway key: your phone will ask you
to allow installing it, and a newer build may need the old one uninstalled
first, **which deletes its data, so export your bookmarks before updating**.
It does not have document scanning or chip reading; the age check is a typed
birthdate. Data on your phone and computer is separate: move bookmarks by
exporting on one and importing on the other. Press **Lock** when you are done;
switching apps does not lock it.

The desktop builds are x86_64. Outside Flatpak, install `tesseract` to scan documents
and `openssl` for passport chips. The Windows builds are unsigned, so Windows
may warn before running them, and they do not include either program.

## The app

```bash
pip install -e '.[scan]'
```
```bash
python -m persona app
```

- **Home:** your name, a picture and a note about yourself.
- **Age verification:** the age check described below.
- **Bookmarks:** import the HTML file your browser exports, then search, edit,
  reorder and export. Folders can be nested as deep as you like.

The app never uses the network and is not a browser: it lists and organises your
bookmarks but never opens them. Your profile, picture and bookmarks are kept in `~/.offline-persona`, encrypted
with a passphrase you choose when the app first opens. **If you forget it, they
cannot be recovered.** **Lock** saves and closes your data without quitting.
Exported bookmark files are not encrypted.

**Brave:** either export from Brave's bookmark manager and import that HTML file,
or import the file named `Bookmarks` (no extension) from your profile folder:

| System | Usual location |
|---|---|
| Windows | `%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\Default\Bookmarks` |
| macOS | `~/Library/Application Support/BraveSoftware/Brave-Browser/Default/Bookmarks` |
| Linux | `~/.config/BraveSoftware/Brave-Browser/Default/Bookmarks` |

These folders are hidden, so you may need to paste the path into the file window
or copy the file somewhere easier first. The app only reads it. The age record keeps its own
passphrase. The window needs Tk
(on Linux, the `python3-tk` package).

## Offline age check (prototype)

Check a document once, on your own computer, then delete it. Services get a
"yes, over 18" answer and nothing about who you are.

**This is not real age verification yet.** It does not check that a document is
genuine or that it is yours, and you control the program that signs the answer.
Every answer is marked `self-declared`, and a careful service should reject it.

| Document | How it is read |
|---|---|
| Passport with a chip | NFC reader; the government's signature on the data is checked |
| Passport, national ID card | the machine readable lines |
| US / Canadian driving licence | the barcode on the back |
| Other licences, birth certificates and other documents | you type the birthdate and it must appear in the scan |

### Try it
Needs Python 3.10+, and [Tesseract](https://github.com/tesseract-ocr/tesseract) for scanning.

```bash
pip install -e '.[scan,test]'
```
```bash
python -m persona enroll passport --image my-passport.jpg
```
```bash
python -m persona demo
```

### Passport chip check
**Experimental.** If it fails, please open an issue with the error message, your
reader model and the issuing country. Never post your passport details, its
`<<<` lines, chip files, photos or vault file.

Not yet tried with a real passport or reader. On Linux, installing the reader
support needs `libpcsclite-dev` and `swig`, and the `pcscd` service running.

You need a PC/SC NFC reader (`pip install -e '.[chip]'`), the `openssl` program,
and the country signing certificates (CSCA) you trust, as one PEM file. Get them
from your government or an official master list; none are bundled.

```bash
python -m persona enroll passport --chip --csca csca.pem
```

This catches forged or edited passport data. It does **not** detect a copied chip
or a borrowed passport, and it does not check revocation lists. Services still
get `self-declared`: they cannot tell that your copy of the program really did
the check.

To answer a request yourself, save `{"service": "chat.example", "nonce": "abc"}`
to a file and run `python -m persona approve request.json`.

### What is kept
One encrypted file (`~/.offline-persona.vault`) holding "over 18", how the
document was read, and a random secret. No birthdate, name, number or picture.
Nothing is sent over the network.

### Known limits
- Easy to fake: edited pictures, typed input, someone else's document, or a changed program.
- A service is named by the request itself, so a dishonest one could pass on another's challenge.
- The passphrase is the only protection; there is no hardware key yet.
- Only the age of 18 is supported. Some places use another age.
- Printed-text reading is English-oriented and has only unit tests, not real documents.

### Next
1. Zero-knowledge proofs, so a service can check the passport signature without seeing the data.
2. PACE and chip authentication (detects copied chips).
3. Device-bound keys, and a check that the holder matches the document.
