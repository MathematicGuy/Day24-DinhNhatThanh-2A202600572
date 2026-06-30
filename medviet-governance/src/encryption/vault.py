# src/encryption/vault.py
import os
import json
import base64
import hashlib
import pandas as pd
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class SimpleVault:
    """
    Envelope encryption pattern (replaces AWS KMS for local dev).

    Architecture:
        Master Key (KEK) → encrypts → Data Key (DEK) → encrypts → Data
    """

    def __init__(self, master_key_path: str = ".vault_key"):
        self.master_key_path = master_key_path
        self.kek = self._load_or_create_kek()

    def _load_or_create_kek(self) -> bytes:
        """
        Load KEK from file if exists,
        otherwise generate 32-byte random key and save to file.
        IMPORTANT: In production, KEK must be stored in HSM/KMS, not a file.
        """
        if os.path.exists(self.master_key_path):
            with open(self.master_key_path, "rb") as f:
                return base64.b64decode(f.read())
        else:
            kek = os.urandom(32)  # 256-bit key
            with open(self.master_key_path, "wb") as f:
                f.write(base64.b64encode(kek))
            return kek

    def generate_dek(self) -> tuple[bytes, bytes]:
        """
        Generate a new Data Encryption Key (DEK).
        Returns (plaintext_dek, encrypted_dek).
        Uses AESGCM to encrypt DEK with KEK.
        """
        plaintext_dek = os.urandom(32)

        # Encrypt DEK with KEK
        aesgcm = AESGCM(self.kek)
        nonce = os.urandom(12)
        encrypted_dek = nonce + aesgcm.encrypt(nonce, plaintext_dek, None)

        return plaintext_dek, encrypted_dek

    def decrypt_dek(self, encrypted_dek: bytes) -> bytes:
        """
        Decrypt encrypted DEK with KEK.
        Returns plaintext DEK.
        """
        nonce = encrypted_dek[:12]
        ciphertext = encrypted_dek[12:]
        aesgcm = AESGCM(self.kek)
        return aesgcm.decrypt(nonce, ciphertext, None)

    def encrypt_data(self, plaintext: str) -> dict:
        """
        Implement envelope encryption.
        1. Generate new DEK
        2. Encrypt data with plaintext DEK
        3. Delete plaintext DEK from memory
        4. Return dict with encrypted_dek and ciphertext (base64 encoded)

        Return format:
        {
            "encrypted_dek": "<base64>",
            "ciphertext": "<base64>",
            "algorithm": "AES-256-GCM"
        }
        """
        plaintext_dek, encrypted_dek = self.generate_dek()

        # Encrypt data with plaintext_dek
        aesgcm = AESGCM(plaintext_dek)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode(), None)

        # Delete plaintext DEK from memory
        del plaintext_dek

        return {
            "encrypted_dek": base64.b64encode(encrypted_dek).decode(),
            "ciphertext": base64.b64encode(nonce + ciphertext).decode(),
            "algorithm": "AES-256-GCM"
        }

    def decrypt_data(self, encrypted_payload: dict) -> str:
        """
        Decrypt data from envelope encryption payload.
        1. Decrypt DEK with KEK
        2. Decrypt data with DEK
        3. Return plaintext string
        """
        encrypted_dek = base64.b64decode(encrypted_payload["encrypted_dek"])
        ciphertext_with_nonce = base64.b64decode(encrypted_payload["ciphertext"])

        # Decrypt DEK with KEK
        plaintext_dek = self.decrypt_dek(encrypted_dek)
        # Extract nonce (first 12 bytes) and ciphertext (remaining bytes)
        nonce = ciphertext_with_nonce[:12]
        ciphertext = ciphertext_with_nonce[12:]

        aesgcm = AESGCM(plaintext_dek)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        del plaintext_dek

        return plaintext.decode()

    def encrypt_column(self, df, column: str) -> pd.DataFrame:
        """
        Encrypt a column in the DataFrame.
        Replace original values with JSON string of encrypted payload.
        """
        df = df.copy()
        df[column] = df[column].apply(
            lambda x: json.dumps(self.encrypt_data(str(x)))
        )
        return df
