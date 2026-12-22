import hashlib
import shutil
import subprocess
from datetime import date

import pytest

from persona import chip, passport
from persona.documents import DocumentError

h = bytes.fromhex
TODAY = date(2026, 12, 22)

# Worked example from ICAO 9303 part 11, appendix D.
INFO = "L898902C<369080619406236"
SELECT = h("0CA4020C158709016375432908C044F68E08BF8B92D635FF24F800")
READ = h("0CB000000D9701048E08ED6705417E96BA5500")


def test_icao_access_control_and_secure_messaging():
    script = [
        (h("00A4040C07A0000002471001"), b""),
        (h("0084000008"), h("4608F91988702212")),
        (h("0082000028"
           "72C29C2371CC9BDB65B779B8E8D37B29ECC154AA56A8799FAE2F498F76ED92F2"
           "5F1448EEA8AD90A728"),
         h("46B9342A41396CD7386BF5803104D7CEDC122B9132139BAF2EEDC94EE178534F"
           "2F2D235D074D7449")),
        (SELECT, h("990290008E08FA855A5D4C50A8ED")),
        (READ, h("8709019FF0EC34F9922651990290008E08AD55CC17140B2DED")),
    ]

    def transmit(apdu):
        expected, reply = script.pop(0)
        assert apdu == expected
        return reply, 0x9000

    randoms = [h("781723860C06C226"), h("0B795240CB7049B01C19B33E32804F0B")]
    session = chip.Chip(transmit, random=lambda n: randoms.pop(0))
    session.open(INFO)
    session.secure(0xA4, 0x02, 0x0C, h("011E"))
    assert session.secure(0xB0, 0, 0, expect=4) == h("60145F01")
    assert not script


def test_key_information():
    line = "L898902C<3UTO6908061F9406236ZE184226B<<<<<14"
    assert chip.key_information(line) == INFO
    with pytest.raises(DocumentError):
        chip.key_information(line.replace("690806", "690807"))


def test_read_file_joins_chunks():
    content = bytes([0x77, 0x82, 0x02, 0x00]) + bytes(range(256)) * 2
    session = chip.Chip(None)

    def secure(ins, p1, p2, data=b"", expect=0):
        start = p1 << 8 | p2
        return content[start:start + expect] if ins == 0xB0 else b""

    session.secure = secure
    assert session.read_file(chip.SOD) == content


def item(tag, *parts):
    value = b"".join(parts)
    size = len(value)
    length = bytes([size]) if size < 128 else b"\x82" + size.to_bytes(2, "big")
    return tag.to_bytes(2 if tag > 255 else 1, "big") + length + value


def openssl(*args):
    subprocess.run(["openssl", *map(str, args)], check=True, capture_output=True)


def authority(folder, name, *key_options):
    """A pretend country: signing authority plus a document signer."""
    ca_key, ca = folder / f"{name}.key", folder / f"{name}.pem"
    ds_key, csr, ds = (folder / f"{name}-ds.{x}" for x in ("key", "csr", "pem"))
    openssl("genpkey", *key_options, "-out", ca_key)
    openssl("req", "-x509", "-new", "-key", ca_key, "-subj", f"/CN={name}", "-days", 30, "-out", ca)
    openssl("genpkey", *key_options, "-out", ds_key)
    openssl("req", "-new", "-key", ds_key, "-subj", f"/CN={name} signer", "-out", csr)
    openssl("x509", "-req", "-in", csr, "-CA", ca, "-CAkey", ca_key, "-CAcreateserial",
            "-days", 30, "-out", ds)
    return ca, ds, ds_key


DG1 = item(0x61, item(0x5F1F,
                      b"P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<"
                      b"L898902C36UTO7408122F1204159ZE184226B<<<<<10"))
SHA256 = h("608648016503040201")


def make_sod(folder, ds, ds_key):
    content = item(0x30, item(0x02, b"\0"), item(0x30, item(0x06, SHA256)),
                   item(0x30, item(0x30, item(0x02, b"\x01"),
                                   item(0x04, hashlib.sha256(DG1).digest()))))
    (folder / "content").write_bytes(content)
    openssl("cms", "-sign", "-binary", "-nodetach", "-outform", "DER", "-md", "sha256",
            "-econtent_type", "2.23.136.1.1.1", "-in", folder / "content",
            "-signer", ds, "-inkey", ds_key, "-out", folder / "sod")
    return item(0x77, (folder / "sod").read_bytes())


needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="openssl not installed")
RSA = ("-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048")
# Some countries write out the curve's numbers instead of naming it.
EXPLICIT_EC = ("-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:brainpoolP256r1",
               "-pkeyopt", "ec_param_enc:explicit")


@needs_openssl
@pytest.mark.parametrize("key", [RSA, EXPLICIT_EC], ids=["rsa", "explicit-ec"])
def test_genuine_chip(tmp_path, key):
    ca, ds, ds_key = authority(tmp_path, "utopia", *key)
    sod = make_sod(tmp_path, ds, ds_key)
    assert passport.birthdate_from_chip(DG1, sod, ca, TODAY) == date(1974, 8, 12)


@needs_openssl
def test_explicit_curve_forgeries(tmp_path):
    ca, ds, ds_key = authority(tmp_path, "utopia", *EXPLICIT_EC)
    sod = make_sod(tmp_path, ds, ds_key)
    other = tmp_path / "other"
    other.mkdir()
    impostor, _, _ = authority(other, "utopia", *EXPLICIT_EC)  # same name, different key
    with pytest.raises(DocumentError, match="trusted"):
        passport.birthdate_from_chip(DG1, sod, impostor, TODAY)
    with pytest.raises(DocumentError, match="trusted"):
        passport.birthdate_from_chip(DG1, sod[:-1] + bytes([sod[-1] ^ 1]), ca, TODAY)


@needs_openssl
def test_forgeries(tmp_path):
    ca, ds, ds_key = authority(tmp_path, "utopia", *RSA)
    other_ca, _, _ = authority(tmp_path, "elsewhere", *RSA)
    sod = make_sod(tmp_path, ds, ds_key)
    with pytest.raises(DocumentError, match="does not match"):
        passport.birthdate_from_chip(DG1.replace(b"7408122", b"6408125"), sod, ca, TODAY)
    with pytest.raises(DocumentError, match="trusted"):
        passport.birthdate_from_chip(DG1, sod, other_ca, TODAY)
    with pytest.raises((DocumentError, ValueError)):
        passport.birthdate_from_chip(DG1, sod[:40], ca, TODAY)
