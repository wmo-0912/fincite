"""AES-GCM encryption for user-provided model API keys."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


@dataclass(frozen=True, slots=True)
class EncryptedSecret:
    ciphertext: bytes
    nonce: bytes
    fingerprint: str


class SecretCipher:
    def __init__(self, master_secret: str) -> None:
        if len(master_secret) < 16:
            raise ValueError("master secret must be at least 16 characters")
        self.key = hashlib.sha256(master_secret.encode("utf-8")).digest()

    def encrypt(self, value: str, *, associated_data: bytes | None = None) -> EncryptedSecret:
        nonce = os.urandom(12)
        ciphertext = AESGCM(self.key).encrypt(
            nonce,
            value.encode("utf-8"),
            associated_data,
        )
        return EncryptedSecret(
            ciphertext=ciphertext,
            nonce=nonce,
            fingerprint=hashlib.sha256(value.encode("utf-8")).hexdigest()[:16],
        )

    def decrypt(
        self,
        ciphertext: bytes,
        nonce: bytes,
        *,
        associated_data: bytes | None = None,
    ) -> str:
        plaintext = AESGCM(self.key).decrypt(nonce, ciphertext, associated_data)
        return plaintext.decode("utf-8")
