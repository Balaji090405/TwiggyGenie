"""Password hashing utilities powered by pwdlib (Argon2id)."""

from pwdlib import PasswordHash

_password_hasher = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against its stored hash."""
    if not plain_password or not hashed_password:
        return False
    return _password_hasher.verify(plain_password, hashed_password)
