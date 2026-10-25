"""Deterministic, value-free sanitization for optional AI-extracted CV fields."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import re
from typing import Callable, Protocol
from urllib.parse import urlsplit

from pydantic import EmailStr, HttpUrl, TypeAdapter, ValidationError

from app.schemas.cv import CVPersonalInfo


INVALID_OPTIONAL_FIELD_DROPPED = "INVALID_OPTIONAL_FIELD_DROPPED"
UNSUPPORTED_AI_FIELD_DROPPED = "UNSUPPORTED_AI_FIELD_DROPPED"

_DROP = object()
_EMAIL_ADAPTER = TypeAdapter(EmailStr)
_URL_ADAPTER = TypeAdapter(HttpUrl)
_ALLOWED_PHONE = re.compile(r"[0-9 +().-]+\Z")
_SCHEME_PREFIX = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
_HOST_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z")
_ASCII_TLD = re.compile(r"(?:[A-Za-z]{2,63}|xn--[A-Za-z0-9-]{2,59})\Z")


def _max_length(model: type, field_name: str) -> int:
    for constraint in model.model_fields[field_name].metadata:
        value = getattr(constraint, "max_length", None)
        if isinstance(value, int):
            return value
    raise RuntimeError(f"Missing max_length constraint for {model.__name__}.{field_name}")


_PHONE_MAX_LENGTH = _max_length(CVPersonalInfo, "phone")


class DropDiagnostics(Protocol):
    def record_contact_field_drop(self, field: str, code: str) -> None: ...


Sanitizer = Callable[[object], object]


@dataclass(frozen=True)
class OptionalFieldPolicy:
    section: str
    field: str
    sanitizer: Sanitizer
    collection: bool = False
    remove_key: bool = False
    diagnostic_code: str = INVALID_OPTIONAL_FIELD_DROPPED


def _valid_hostname(hostname: str | None) -> bool:
    if not hostname or "." not in hostname or hostname.startswith(".") or hostname.endswith("."):
        return False
    try:
        ascii_hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError:
        return False
    if len(ascii_hostname) > 253:
        return False
    labels = ascii_hostname.split(".")
    if any(not _HOST_LABEL.fullmatch(label) for label in labels):
        return False
    return _ASCII_TLD.fullmatch(labels[-1]) is not None


def _safe_http_url(value: object) -> str | object:
    if not isinstance(value, str):
        return _DROP
    candidate = value.strip()
    if not candidate or any(character.isspace() for character in candidate):
        return _DROP

    scheme_match = _SCHEME_PREFIX.match(candidate)
    if scheme_match:
        scheme = scheme_match.group(1).lower()
        # A dot in the apparent prefix means this may be a scheme-less host
        # with a port, for example example.com:8443/path.
        if "." not in scheme_match.group(1) and scheme not in {"http", "https"}:
            return _DROP
        normalized = candidate if scheme in {"http", "https"} else f"https://{candidate}"
    else:
        normalized = f"https://{candidate}"

    try:
        parsed = urlsplit(normalized)
        # Accessing port also rejects malformed/non-numeric/out-of-range ports.
        parsed.port
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or parsed.username is not None
            or parsed.password is not None
            or not _valid_hostname(parsed.hostname)
        ):
            return _DROP
        _URL_ADAPTER.validate_python(normalized)
    except (TypeError, ValueError, ValidationError):
        return _DROP
    return normalized


def _host_url(*allowed_hosts: str) -> Sanitizer:
    expected = frozenset(host.casefold() for host in allowed_hosts)

    def sanitize(value: object) -> object:
        normalized = _safe_http_url(value)
        if normalized is _DROP:
            return _DROP
        try:
            hostname = urlsplit(normalized).hostname
        except ValueError:
            return _DROP
        return normalized if hostname and hostname.casefold() in expected else _DROP

    return sanitize


def _email(value: object) -> object:
    if not isinstance(value, str):
        return _DROP
    candidate = value.strip()
    if not candidate:
        return _DROP
    try:
        _EMAIL_ADAPTER.validate_python(candidate)
    except ValidationError:
        return _DROP
    return candidate


def _phone(value: object) -> object:
    if not isinstance(value, str):
        return _DROP
    candidate = value.strip()
    digit_count = sum(character in "0123456789" for character in candidate)
    if (
        not candidate
        or len(candidate) > _PHONE_MAX_LENGTH
        or not 6 <= digit_count <= 15
        or _ALLOWED_PHONE.fullmatch(candidate) is None
    ):
        return _DROP
    return candidate


def _drop_ai_avatar(_: object) -> object:
    return _DROP


OPTIONAL_FIELD_POLICIES: tuple[OptionalFieldPolicy, ...] = (
    OptionalFieldPolicy("personal_info", "email", _email),
    OptionalFieldPolicy("personal_info", "phone", _phone),
    OptionalFieldPolicy(
        "personal_info", "github_url", _host_url("github.com", "www.github.com")
    ),
    OptionalFieldPolicy(
        "personal_info", "linkedin_url", _host_url("linkedin.com", "www.linkedin.com")
    ),
    OptionalFieldPolicy("personal_info", "portfolio_url", _safe_http_url),
    OptionalFieldPolicy(
        "personal_info",
        "avatar_url",
        _drop_ai_avatar,
        remove_key=True,
        diagnostic_code=UNSUPPORTED_AI_FIELD_DROPPED,
    ),
    OptionalFieldPolicy("projects", "project_url", _safe_http_url, collection=True),
    OptionalFieldPolicy(
        "certificates", "credential_url", _safe_http_url, collection=True
    ),
)


def _sanitize_parent(
    parent: dict,
    *,
    path: str,
    policy: OptionalFieldPolicy,
    diagnostics: DropDiagnostics | None,
) -> None:
    if policy.field not in parent or parent[policy.field] is None:
        return
    normalized = policy.sanitizer(parent[policy.field])
    if normalized is not _DROP:
        parent[policy.field] = normalized
        return
    if policy.remove_key:
        parent.pop(policy.field, None)
    else:
        parent[policy.field] = None
    if diagnostics is not None:
        diagnostics.record_contact_field_drop(path, policy.diagnostic_code)


def sanitize_optional_cv_fields(
    payload: object,
    diagnostics: DropDiagnostics | None = None,
) -> object:
    """Return an independently sanitized copy without weakening core structure."""

    result = deepcopy(payload)
    if not isinstance(result, dict):
        return result

    for policy in OPTIONAL_FIELD_POLICIES:
        section = result.get(policy.section)
        if policy.collection:
            if not isinstance(section, list):
                continue
            for index, item in enumerate(section):
                if isinstance(item, dict):
                    _sanitize_parent(
                        item,
                        path=f"{policy.section}[{index}].{policy.field}",
                        policy=policy,
                        diagnostics=diagnostics,
                    )
        elif isinstance(section, dict):
            _sanitize_parent(
                section,
                path=f"{policy.section}.{policy.field}",
                policy=policy,
                diagnostics=diagnostics,
            )
    return result
