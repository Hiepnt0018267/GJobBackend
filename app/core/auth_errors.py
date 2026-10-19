from typing import NoReturn

from fastapi import HTTPException


def raise_auth_error(status_code: int, code: str, message: str) -> NoReturn:
    """Raise one consistent machine-readable account-security error."""
    raise HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )
