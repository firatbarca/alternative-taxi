"""Authenticated at-rest encryption using OS Keyring or KMS-injected Fernet keys."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from platformdirs import user_data_dir

from shared.constants import APP_NAME

logger = logging.getLogger(__name__)

KEYRING_SERVICE = f"{APP_NAME}.AtRestEncryption"
KEYRING_USERNAME = "fernet_master_key"


def _load_or_create_local_key() -> bytes:
    """Load a random 256-bit Fernet key from OS Keyring, or fall back to a 0600 keyfile."""
    try:
        import keyring
        from keyring.errors import KeyringError

        existing = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
        if existing:
            return existing.encode("utf-8")
        generated = Fernet.generate_key().decode("utf-8")
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, generated)
        return generated.encode("utf-8")
    except (ImportError, KeyringError, RuntimeError) as exc:
        logger.warning(
            "OS keyring unavailable (%s); falling back to owner-only 0600 keyfile",
            type(exc).__name__,
        )

    data_dir = Path(user_data_dir(APP_NAME))
    data_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(data_dir, 0o700)
    key_file = data_dir / ".master.key"
    if key_file.exists():
        return key_file.read_bytes().strip()

    key_bytes = Fernet.generate_key()
    fd = os.open(str(key_file), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, key_bytes)
    finally:
        os.close(fd)
    if os.name == "posix":
        os.chmod(key_file, 0o600)
    return key_bytes


class EncryptionService:
    """Encrypts and decrypts sensitive user fields (e.g., home/work addresses) at rest."""

    def __init__(self, key: bytes | None = None) -> None:
        resolved_key = key if key is not None else _load_or_create_local_key()
        self._fernet = Fernet(resolved_key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Failed to decrypt stored value with active encryption key") from exc
