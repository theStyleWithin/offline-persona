"""Read a passport chip through a PC/SC NFC reader, using Basic Access Control.

The chip only talks to someone who knows what is printed on the photo page.
Newer documents that only allow PACE are not supported yet.
"""
import hashlib
import hmac
import os
import re

from cryptography.hazmat.primitives.ciphers import Cipher, modes

try:
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
except ImportError:  # older cryptography
    from cryptography.hazmat.primitives.ciphers.algorithms import TripleDES

from . import der
from .documents import DocumentError, _check_digit

DG1, SOD = 0x0101, 0x011D


def key_information(line2: str) -> str:
    """The second machine readable line of a passport: number, birthdate, expiry."""
    line = re.sub(r"\s", "", line2).upper()
    fields = [line[0:10], line[13:20], line[21:28]]
    for field in fields:
        if not re.fullmatch(r"[A-Z0-9<]+", field) or _check_digit_of(field[:-1]) != field[-1:]:
            raise DocumentError("that line was misread; type the second <<< line again")
    return "".join(fields)


def _check_digit_of(field: str) -> str:
    # Letters count as 10 upwards and < as 0; the shared helper takes numbers.
    values = [0 if c == "<" else int(c, 36) for c in field]
    return str(sum(v * (7, 3, 1)[i % 3] for i, v in enumerate(values)) % 10)


def derive_key(seed: bytes, counter: int) -> bytes:
    raw = hashlib.sha1(seed + counter.to_bytes(4, "big")).digest()[:16]
    return bytes(b & 0xFE | (bin(b >> 1).count("1") + 1) % 2 for b in raw)  # DES parity


def _des3(key: bytes, data: bytes, decrypt: bool = False) -> bytes:
    cipher = Cipher(TripleDES(key + key[:8]), modes.CBC(bytes(8)))
    context = cipher.decryptor() if decrypt else cipher.encryptor()
    return context.update(data) + context.finalize()


def _des(key: bytes, block: bytes, decrypt: bool = False) -> bytes:
    cipher = Cipher(TripleDES(key * 3), modes.ECB())
    context = cipher.decryptor() if decrypt else cipher.encryptor()
    return context.update(block) + context.finalize()


def _pad(data: bytes) -> bytes:
    return data + b"\x80" + bytes(7 - len(data) % 8)


def mac(key: bytes, data: bytes) -> bytes:
    """ISO 9797-1 MAC algorithm 3."""
    data, state = _pad(data), bytes(8)
    for i in range(0, len(data), 8):
        state = _des(key[:8], bytes(a ^ b for a, b in zip(state, data[i:i + 8])))
    return _des(key[:8], _des(key[8:], state, decrypt=True))


class Chip:
    """transmit(apdu) -> (data, status word as int)."""

    def __init__(self, transmit, random=os.urandom):
        self.transmit = transmit
        self.random = random

    def _plain(self, apdu: bytes) -> bytes:
        data, status = self.transmit(apdu)
        if status != 0x9000:
            raise DocumentError(f"the chip refused (status {status:04X})")
        return data

    def open(self, information: str) -> None:
        """Basic Access Control: prove we can see the photo page, agree session keys."""
        seed = hashlib.sha1(information.encode()).digest()[:16]
        k_enc, k_mac = derive_key(seed, 1), derive_key(seed, 2)
        self._plain(bytes.fromhex("00A4040C07A0000002471001"))
        challenge = self._plain(bytes.fromhex("0084000008"))
        ours, our_key = self.random(8), self.random(16)
        sealed = _des3(k_enc, ours + challenge + our_key)
        body = sealed + mac(k_mac, sealed)
        reply = self._plain(bytes.fromhex("0082000028") + body + b"\x28")
        if len(reply) != 40 or not hmac.compare_digest(mac(k_mac, reply[:32]), reply[32:]):
            raise DocumentError("the chip did not accept the printed details")
        opened = _des3(k_enc, reply[:32], decrypt=True)
        if opened[:8] != challenge or opened[8:16] != ours:
            raise DocumentError("the chip's reply does not match")
        session = bytes(a ^ b for a, b in zip(our_key, opened[16:]))
        self.start_session(derive_key(session, 1), derive_key(session, 2), challenge[4:] + ours[4:])

    def start_session(self, k_enc: bytes, k_mac: bytes, counter: bytes) -> None:
        self.k_enc, self.k_mac, self.counter = k_enc, k_mac, int.from_bytes(counter, "big")

    def _count(self) -> bytes:
        self.counter += 1
        return self.counter.to_bytes(8, "big")

    def secure(self, ins: int, p1: int, p2: int, data: bytes = b"", expect: int = 0) -> bytes:
        """Send one command under secure messaging and return the decrypted reply."""
        header = bytes([0x0C, ins, p1, p2])
        body = b""
        if data:
            sealed = b"\x01" + _des3(self.k_enc, _pad(data))
            body = bytes([0x87, len(sealed)]) + sealed
        if expect:
            body += bytes([0x97, 1, expect])
        body += b"\x8e\x08" + mac(self.k_mac, self._count() + _pad(header) + body)
        reply = self._plain(header + bytes([len(body)]) + body + b"\x00")

        counter, checked, parts, offset = self._count(), b"", {}, 0
        while offset < len(reply):
            tag, content, end = der.read(reply, offset)
            parts[tag] = content
            if tag != 0x8E:
                checked += reply[offset:end]
            offset = end
        if not hmac.compare_digest(mac(self.k_mac, counter + checked), parts.get(0x8E, b"")):
            raise DocumentError("the chip's reply was damaged or altered")
        if parts.get(0x99) != b"\x90\x00":
            raise DocumentError("the chip could not read that file")
        if 0x87 not in parts:
            return b""
        opened = _des3(self.k_enc, parts[0x87][1:], decrypt=True)
        return opened[:opened.rindex(b"\x80")]

    def read_file(self, file_id: int) -> bytes:
        self.secure(0xA4, 0x02, 0x0C, file_id.to_bytes(2, "big"))
        data = self.secure(0xB0, 0, 0, expect=4)
        if len(data) < 4:
            raise DocumentError("the chip file is too short")
        length = data[1]
        total = 2 + length
        if length & 0x80:
            count = length & 0x7F
            total = 2 + count + int.from_bytes(data[2:2 + count], "big")
        if total > 0x7FFF:
            raise DocumentError("the chip file is too large")
        while len(data) < total:
            piece = self.secure(0xB0, len(data) >> 8, len(data) & 0xFF,
                                expect=min(0xDF, total - len(data)))
            if not piece:
                raise DocumentError("the chip stopped sending data")
            data += piece
        return data[:total]


def read_passport(line2: str):
    """Return (EF.DG1, EF.SOD) from the passport on the first NFC reader."""
    information = key_information(line2)
    try:
        from smartcard.System import readers
    except ImportError:
        raise DocumentError("reading a chip needs: pip install 'offline-persona[chip]'") from None
    try:
        available = readers()
        if not available:
            raise DocumentError("no NFC reader found")
        connection = available[0].createConnection()
        connection.connect()

        def transmit(apdu):
            data, sw1, sw2 = connection.transmit(list(apdu))
            return bytes(data), sw1 << 8 | sw2

        chip = Chip(transmit)
        chip.open(information)
        return chip.read_file(DG1), chip.read_file(SOD)
    except DocumentError:
        raise
    except Exception as error:  # pyscard raises its own exception types
        raise DocumentError(f"could not talk to the chip: {error}") from None
