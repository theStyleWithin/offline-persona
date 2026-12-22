"""How a service asks "are you over 18?" and checks the answer.

The signature shows the answer is fresh, meant for this service and unaltered.
It does NOT show the claim is true: the signing key is made on the user's own
computer. That is why every answer says "self-declared".
"""
import json
import os
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ASSURANCE = "self-declared"
LIFETIME = 120  # seconds


class Rejected(ValueError):
    pass


def _message(response: dict) -> bytes:
    signed = {k: v for k, v in response.items() if k != "signature"}
    return json.dumps(signed, sort_keys=True, separators=(",", ":")).encode()


def answer(request: dict, record: dict) -> dict:
    """Build the reply. A different key per service, so services cannot match users."""
    service = request["service"]
    seed = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=b"offline-persona service key:" + service.encode()
                ).derive(bytes.fromhex(record["secret"]))
    key = Ed25519PrivateKey.from_private_bytes(seed)
    public = key.public_key().public_bytes(serialization.Encoding.Raw,
                                           serialization.PublicFormat.Raw)
    response = {"service": service, "nonce": request["nonce"], "over18": record["over18"],
                "assurance": ASSURANCE, "key": public.hex()}
    response["signature"] = key.sign(_message(response)).hex()
    return response


class Verifier:
    """What a service such as a chat app would run."""

    def __init__(self, service: str, accept_self_declared: bool = False, clock=time.time):
        self.service = service
        self.accept_self_declared = accept_self_declared
        self.clock = clock
        self._pending = {}

    def challenge(self) -> dict:
        nonce = os.urandom(16).hex()
        self._pending[nonce] = self.clock() + LIFETIME
        return {"service": self.service, "nonce": nonce}

    def verify(self, response: dict) -> None:
        """Return if the user may be treated as an adult, otherwise raise Rejected."""
        try:
            expires = self._pending.pop(response["nonce"], None)  # one use only
            if expires is None or self.clock() > expires:
                raise Rejected("unknown, used or expired challenge")
            if response["service"] != self.service:
                raise Rejected("answer was made for another service")
            key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(response["key"]))
            key.verify(bytes.fromhex(response["signature"]), _message(response))
            if response["over18"] is not True:
                raise Rejected("not an adult")
            if response["assurance"] != ASSURANCE:
                raise Rejected("unsupported assurance level")
        except (InvalidSignature, KeyError, TypeError) as error:
            raise Rejected("answer is malformed or was altered") from error
        if not self.accept_self_declared:
            raise Rejected("this service does not accept self-declared age")
