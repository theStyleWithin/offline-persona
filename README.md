# offline-persona
a simple offline bio of your offline and online digital self. Your computer and what you do on it is essentially an extension of yourself.

## First feature: offline age check (prototype)

Check a document once, on your own computer, then delete it. Services get a
"yes, over 18" answer and nothing about who you are.

**This is not real age verification yet.** It does not check that a document is
genuine or that it is yours, and you control the program that signs the answer.
Every answer is marked `self-declared`, and a careful service should reject it.

| Document | How it is read |
|---|---|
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
1. Read passport chips over NFC and check the government's signature.
2. Zero-knowledge proofs, so a service can check that signature without seeing the data.
3. Device-bound keys, and a check that the holder matches the document.
