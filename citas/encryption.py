import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models


ENCRYPTION_PREFIX = "ENC$v1$"


def _get_fernet() -> Fernet:
    """Obtiene la instancia Fernet configurada para cifrado de datos sensibles de salud."""
    raw_key = getattr(settings, "FIELD_ENCRYPTION_KEY", None)
    if raw_key:
        key_bytes = raw_key.encode("ascii") if isinstance(raw_key, str) else raw_key
        return Fernet(key_bytes)

    digest = hashlib.sha256(
        f"clinica-rnf01:{settings.SECRET_KEY}".encode("utf-8")
    ).digest()
    derived_key = base64.urlsafe_b64encode(digest)
    return Fernet(derived_key)


def encrypt_value(plaintext: str) -> str:
    """Cifra un texto plano usando Fernet (AES-128-CBC + HMAC-SHA256)."""
    if plaintext is None or plaintext == "":
        return plaintext
    if isinstance(plaintext, str) and plaintext.startswith(ENCRYPTION_PREFIX):
        return plaintext
    token = _get_fernet().encrypt(str(plaintext).encode("utf-8")).decode("ascii")
    return f"{ENCRYPTION_PREFIX}{token}"


def decrypt_value(ciphertext: str) -> str:
    """Descifra un valor cifrado con el prefijo ENC$v1$."""
    if ciphertext is None or ciphertext == "":
        return ciphertext
    if not isinstance(ciphertext, str) or not ciphertext.startswith(ENCRYPTION_PREFIX):
        return ciphertext
    token = ciphertext[len(ENCRYPTION_PREFIX):].encode("ascii")
    try:
        return _get_fernet().decrypt(token).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("No se pudo descifrar el dato clínico protegido.") from exc


class EncryptedTextField(models.TextField):
    """Campo de texto cifrado en reposo para datos clínicos confidenciales (RNF-01)."""

    description = "Texto cifrado en base de datos mediante Fernet"

    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        return decrypt_value(value)

    def to_python(self, value):
        if value is None:
            return value
        return decrypt_value(str(value))

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "":
            return value
        return encrypt_value(value)


class EncryptedCharField(EncryptedTextField):
    """Campo corto cifrado en reposo (almacenado como TextField cifrado)."""

    def __init__(self, *args, **kwargs):
        self.logical_max_length = kwargs.pop("max_length", 255)
        super().__init__(*args, **kwargs)
