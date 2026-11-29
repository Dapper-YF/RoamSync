import re
import string
import unicodedata
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException

Kind = Literal["email", "phone"]
Channel = Literal["web", "mobile"]

HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

# Include common phrases that can pass the length requirement, in addition to obvious repetitions.
COMMON_PASSWORDS = frozenset({
    "123456789012345", "1234567890123456", "12345678901234567890", "111111111111111",
    "passwordpassword", "password12345678", "password123456789", "iloveyouiloveyou",
    "qwertyuiopasdfgh", "qwertyuiopasdfghjkl", "abcdefghijklmnopqrstuvwxyz",
})
EMAIL_LOCAL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}")
DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
PASSWORD_GROUPS = tuple(frozenset(group) for group in (
    string.ascii_uppercase, string.ascii_lowercase, string.digits, string.punctuation,
))
PASSWORD_CHARACTERS = frozenset().union(*PASSWORD_GROUPS)


def error(status: int, code: str, message: str, field: str | None = None) -> HTTPException:
    detail = {"code": code, "message": message}
    if field:
        detail["field"] = field
    return HTTPException(status, detail=detail)


def normalize_identifier(kind: Kind, value: str) -> str:
    value = unicodedata.normalize("NFKC", value).strip().casefold()
    if kind == "phone":
        number = re.sub(r"[ -]", "", value)
        valid = re.fullmatch(r"(?:\+86)?(1[3-9][0-9]{9})", number)
        if valid:
            return "+86" + valid.group(1)
        raise error(422, "invalid_identifier", "请输入有效的中国大陆手机号。", "identifier")
    local, at, domain = value.rpartition("@")
    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        domain = ""
    labels = domain.split(".")
    if (
        at and EMAIL_LOCAL.fullmatch(local) and not local.startswith(".") and not local.endswith(".")
        and ".." not in local and len(labels) >= 2 and all(DOMAIN_LABEL.fullmatch(part) for part in labels)
        and len(local) + len(domain) + 1 <= 254
    ):
        return f"{local}@{domain}"
    raise error(422, "invalid_identifier", "请输入有效的邮箱地址。", "identifier")


def normalize_password(value: str) -> str:
    return unicodedata.normalize("NFC", value)


def validate_new_password(value: str, identifier: str, field: str = "password") -> str:
    characters = set(value)
    if (
        not 8 <= len(value) <= 128
        or not characters <= PASSWORD_CHARACTERS
        or not all(characters & group for group in PASSWORD_GROUPS)
    ):
        raise error(
            422, "invalid_password",
            "密码须为 8 至 128 个字符，并含英文大写、小写、数字和标点符号。", field,
        )
    folded = value.casefold()
    if folded in COMMON_PASSWORDS or folded == identifier.casefold() or len(set(folded)) < 3:
        raise error(422, "weak_password", "请设置更难猜的密码。", field)
    return value


def verify_password(encoded: str, value: str) -> bool:
    try:
        return bool(HASHER.verify(encoded, value))
    except (VerificationError, ValueError):
        return False
