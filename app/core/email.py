def normalize_email(email: str) -> str:
    """Return the single canonical representation used by authentication."""
    return email.strip().casefold()
