import os
import shutil
from datetime import date

import pytest

from persona import documents, protocol, vault
from persona.documents import DocumentError

TODAY = date(2026, 12, 22)
# ICAO 9303 specimen (fictional country "Utopia").
PASSPORT = ("P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<\n"
            "L898902C36UTO7408122F1204159ZE184226B<<<<<10")
ID_CARD = ("I<UTOD231458907<<<<<<<<<<<<<<<\n"
           "7408122F1204159UTO<<<<<<<<<<<6\n"
           "ERIKSSON<<ANNA<MARIA<<<<<<<<<<")


@pytest.mark.parametrize("born,adult", [
    (date(2008, 12, 22), True), (date(2008, 12, 23), False),
])
def test_eighteenth_birthday(born, adult):
    assert documents.is_adult(born, TODAY) is adult


def test_leap_day():
    assert not documents.is_adult(date(2008, 2, 29), date(2026, 2, 28))
    assert documents.is_adult(date(2008, 2, 29), date(2026, 3, 1))


@pytest.mark.parametrize("mrz", [PASSPORT, ID_CARD])
def test_mrz(mrz):
    assert documents.birthdate_from_mrz(mrz, TODAY) == date(1974, 8, 12)


@pytest.mark.parametrize("mrz", [
    PASSPORT.replace("7408122", "6408122"), "V<" + PASSPORT[2:], "hello",
])
def test_bad_mrz(mrz):
    with pytest.raises(DocumentError):
        documents.birthdate_from_mrz(mrz, TODAY)


def test_licence_barcode():
    us = "@\n\x1e\rANSI 636000\nDBB08121974\nDCGUSA\n"
    ca = "@\n\x1e\rANSI 636000\nDBB19740812\nDCGCAN\n"
    assert documents.birthdate_from_aamva(us) == date(1974, 8, 12)
    assert documents.birthdate_from_aamva(ca) == date(1974, 8, 12)


@pytest.mark.parametrize("text", [
    "3. 12.08.1974 UNITED KINGDOM", "Born 12 August 1974", "DOB: 08/12/1974", "1974-08-12",
])
def test_printed_dates(text):
    assert documents.date_appears_in(date(1974, 8, 12), text)
    assert not documents.date_appears_in(date(1974, 8, 13), text)


@pytest.fixture
def record(tmp_path):
    path = tmp_path / "v"
    vault.create(path, "correct horse", "mrz")
    return vault.open_vault(path, "correct horse")


def test_vault_hides_everything(tmp_path):
    path = tmp_path / "v"
    vault.create(path, "correct horse", "mrz")
    assert "over18" not in path.read_text()
    if os.name == "posix":  # Windows has no such permission bits
        assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(vault.VaultError):
        vault.open_vault(path, "wrong horse")
    with pytest.raises(vault.VaultError):
        vault.create(path, "correct horse", "mrz")


def test_flow(record):
    service = protocol.Verifier("a.example", accept_self_declared=True)
    response = protocol.answer(service.challenge(), record)
    service.verify(response)
    with pytest.raises(protocol.Rejected):  # replay
        service.verify(response)


def test_strict_service_rejects(record):
    service = protocol.Verifier("a.example")
    with pytest.raises(protocol.Rejected, match="self-declared"):
        service.verify(protocol.answer(service.challenge(), record))


def test_altered_and_expired(record):
    now = [0]
    service = protocol.Verifier("a.example", True, clock=lambda: now[0])
    response = protocol.answer(service.challenge(), record)
    with pytest.raises(protocol.Rejected):
        service.verify({**response, "assurance": "verified"})
    response = protocol.answer(service.challenge(), record)
    now[0] = protocol.LIFETIME + 1
    with pytest.raises(protocol.Rejected):
        service.verify(response)


def test_services_cannot_match_users(record):
    keys = {protocol.answer({"service": s, "nonce": "0"}, record)["key"] for s in ("a", "b")}
    assert len(keys) == 2


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract not installed")
def test_scan_specimen_passport(tmp_path):
    pytest.importorskip("pytesseract")
    Image = pytest.importorskip("PIL.Image")
    from PIL import ImageDraw, ImageFont

    from persona import scan

    image = Image.new("L", (1400, 200), 255)
    ImageDraw.Draw(image).multiline_text((30, 40), PASSPORT, fill=0, spacing=20,
                                         font=ImageFont.load_default(size=40))
    path = tmp_path / "specimen.png"
    image.save(path)
    born = documents.birthdate_from_mrz(scan.read_text(path, mrz=True), TODAY)
    assert born == date(1974, 8, 12)


def test_scan_licence_barcode(tmp_path):
    zxingcpp = pytest.importorskip("zxingcpp")
    Image = pytest.importorskip("PIL.Image")
    from persona import scan

    text = "@\n\x1e\rANSI 636000\nDBB08121974\nDCGUSA\n"
    code = zxingcpp.create_barcode(text, zxingcpp.BarcodeFormat.PDF417)
    path = tmp_path / "barcode.png"
    Image.fromarray(code.to_image(scale=3, add_quiet_zones=True)).save(path)
    assert documents.birthdate_from_aamva(scan.read_barcode(path)) == date(1974, 8, 12)
