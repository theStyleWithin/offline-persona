"""Check that passport chip data was signed by a government (ICAO 9303 passive authentication).

This shows the data is unaltered and issued by an authority in the certificate
file you provide. It does NOT show the chip is not a copy, or that the person
holding it is the person named. Revocation lists are not checked.
"""
import hashlib
import subprocess
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization

from . import der
from .documents import DocumentError, birthdate_from_mrz

_LDS_OID = bytes.fromhex("678108010101")  # 2.23.136.1.1.1
_HASHES = {
    bytes.fromhex("2b0e03021a"): "sha1",
    bytes.fromhex("608648016503040204"): "sha224",
    bytes.fromhex("608648016503040201"): "sha256",
    bytes.fromhex("608648016503040202"): "sha384",
    bytes.fromhex("608648016503040203"): "sha512",
}


def _openssl(*args) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["openssl", *map(str, args)], capture_output=True, timeout=30)
    except FileNotFoundError:
        raise DocumentError("chip checking needs the openssl program") from None


def _signed_content(cms: bytes, trusted: Path) -> bytes:
    """Verify the signature and certificate chain; return what was signed."""
    with tempfile.TemporaryDirectory() as folder:
        source, output, signers = (Path(folder, n) for n in ("sod", "content", "signers"))
        source.write_bytes(cms)
        check = ["cms", "-verify", "-binary", "-inform", "DER", "-in", source, "-out", output]
        # The -no-CA* flags stop the system's web certificates being trusted.
        result = _openssl(*check, "-CAfile", trusted, "-no-CApath", "-no-CAstore",
                          "-purpose", "any")
        if result.returncode == 0:
            return output.read_bytes()
        # OpenSSL will not build a chain through keys with written-out curve numbers,
        # which passports use. Check the signature, then the issuer ourselves.
        if (b"explicit ECC parameters" in result.stderr
                and _openssl(*check, "-noverify", "-signer", signers).returncode == 0
                and _all_issued_by(signers, trusted)):
            return output.read_bytes()
    raise DocumentError("the chip's signature is not from a trusted issuing authority")


def _all_issued_by(signers: Path, trusted: Path) -> bool:
    """Is every signer certificate signed directly by a trusted, in-date authority?"""
    try:
        certificates = x509.load_pem_x509_certificates(signers.read_bytes())
        authorities = x509.load_pem_x509_certificates(Path(trusted).read_bytes())
    except (OSError, ValueError):
        return False
    return bool(certificates) and all(
        any(_issued_by(signer, authority) for authority in authorities)
        for signer in certificates)


def _issued_by(signer: x509.Certificate, authority: x509.Certificate) -> bool:
    now = datetime.now(timezone.utc)
    if signer.issuer != authority.subject or not all(
            c.not_valid_before_utc <= now <= c.not_valid_after_utc for c in (signer, authority)):
        return False
    try:
        constraints = authority.extensions.get_extension_for_class(x509.BasicConstraints)
        digest = signer.signature_hash_algorithm
    except (x509.ExtensionNotFound, ValueError, UnsupportedAlgorithm):
        return False
    if not constraints.value.ca or digest is None:
        return False
    with tempfile.TemporaryDirectory() as folder:
        cert, key, body, signature = (Path(folder, n) for n in ("ca", "key", "body", "sig"))
        cert.write_bytes(authority.public_bytes(serialization.Encoding.PEM))
        if _openssl("x509", "-in", cert, "-pubkey", "-noout", "-out", key).returncode != 0:
            return False
        body.write_bytes(signer.tbs_certificate_bytes)
        signature.write_bytes(signer.signature)
        return _openssl("dgst", "-" + digest.name, "-verify", key,
                        "-signature", signature, body).returncode == 0


def birthdate_from_chip(dg1: bytes, sod: bytes, trusted: Path, today: date) -> date:
    """dg1 and sod are the raw chip files EF.DG1 and EF.SOD."""
    if not Path(trusted).is_file():
        raise DocumentError("certificate file not found")
    cms = der.value(sod, 0x77)

    signed_data = der.value(der.items(der.value(cms, 0x30))[1][1], 0x30)
    encapsulated = der.items(der.items(signed_data)[2][1])
    if encapsulated[0] != (0x06, _LDS_OID):
        raise DocumentError("this signature is not for passport data")

    security_object = der.items(der.value(_signed_content(cms, trusted), 0x30))
    algorithm = _HASHES.get(der.items(security_object[1][1])[0][1])
    if not algorithm:
        raise DocumentError("unsupported hash in chip data")
    hashes = {}
    for _, entry in der.items(security_object[2][1]):
        (_, number), (_, digest) = der.items(entry)[:2]
        hashes[int.from_bytes(number, "big")] = digest
    if hashes.get(1) != hashlib.new(algorithm, dg1).digest():
        raise DocumentError("the personal data does not match the government's signature")

    mrz = dict(der.items(der.value(dg1, 0x61))).get(0x5F1F, b"").decode("ascii", "replace")
    width = {88: 44, 72: 36, 90: 30}.get(len(mrz))
    if not width:
        raise DocumentError("unexpected machine readable zone on the chip")
    return birthdate_from_mrz("\n".join(mrz[i:i + width] for i in range(0, len(mrz), width)), today)
