"""Password-based authenticated encryption for temporary original-file copies."""

from __future__ import annotations

import secrets

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"PIISHIELD1"
SALT_BYTES = 16
NONCE_BYTES = 12
KEY_BYTES = 32
ITERATIONS = 600_000
EXTENSION_CODES = {".pdf": 1, ".txt": 2, ".docx": 3}
CODE_EXTENSIONS = {value: key for key, value in EXTENSION_CODES.items()}


class EncryptionError(ValueError):
    """Raised for malformed encrypted files or incorrect passwords."""


def _derive_key(password: str, salt: bytes) -> bytes:
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=KEY_BYTES, salt=salt, iterations=ITERATIONS
    ).derive(password.encode("utf-8"))


def encrypt_original(data: bytes, extension: str, password: str) -> bytes:
    normalized_extension = extension.lower()
    code = EXTENSION_CODES.get(normalized_extension)
    if code is None:
        raise EncryptionError("This file type cannot be encrypted by this prototype.")
    header = MAGIC + bytes([code])
    salt = secrets.token_bytes(SALT_BYTES)
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = AESGCM(_derive_key(password, salt)).encrypt(nonce, data, header)
    return header + salt + nonce + ciphertext


def decrypt_original(envelope: bytes, password: str) -> tuple[bytes, str]:
    minimum_length = len(MAGIC) + 1 + SALT_BYTES + NONCE_BYTES + 16
    if len(envelope) < minimum_length or not envelope.startswith(MAGIC):
        raise EncryptionError("This is not a supported PII Shield encrypted file.")
    header_end = len(MAGIC) + 1
    header = envelope[:header_end]
    extension = CODE_EXTENSIONS.get(envelope[len(MAGIC)])
    if extension is None:
        raise EncryptionError("The encrypted file has an unsupported format marker.")
    salt_start = header_end
    nonce_start = salt_start + SALT_BYTES
    ciphertext_start = nonce_start + NONCE_BYTES
    salt = envelope[salt_start:nonce_start]
    nonce = envelope[nonce_start:ciphertext_start]
    try:
        plaintext = AESGCM(_derive_key(password, salt)).decrypt(
            nonce, envelope[ciphertext_start:], header
        )
    except Exception as exc:
        raise EncryptionError("The password is incorrect or the encrypted file is damaged.") from exc
    return plaintext, extension
