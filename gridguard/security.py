"""Password hashing and password rules (standard library only, no extra packages)."""
import hashlib
import hmac
import os
import re
import secrets

from . import config

_N, _R, _P = 2 ** 14, 8, 1          # scrypt cost settings
_MAXMEM = 64 * 1024 * 1024


def hash_password(password: str) -> str:
    """Turn a password into a salted one-way hash. The password itself is never stored."""
    salt = os.urandom(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32, maxmem=_MAXMEM)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r),
                             p=int(p), dklen=len(expected) // 2, maxmem=_MAXMEM)
        return hmac.compare_digest(key.hex(), expected)
    except (ValueError, TypeError):
        return False


DUMMY_HASH = hash_password("this-is-not-a-real-password-1")   # used so unknown e-mails take equally long


def password_problems(password: str, email: str = "") -> list:
    """Return a list of plain-English problems (empty list = password is acceptable)."""
    problems = []
    if len(password) < config.MIN_PASSWORD_LENGTH:
        problems.append(f"Use at least {config.MIN_PASSWORD_LENGTH} characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        problems.append("Include both letters and numbers.")
    if email and password.lower() == email.lower():
        problems.append("The password must not be your e-mail address.")
    return problems


def generate_password() -> str:
    """A random password that always satisfies the rules (used for demo accounts and resets)."""
    while True:
        candidate = secrets.token_urlsafe(12)
        if not password_problems(candidate):
            return candidate
