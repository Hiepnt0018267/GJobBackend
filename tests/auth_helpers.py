from datetime import datetime, timezone

from app.core import database as database_module
from app.models.user import User


def mark_email_verified(email: str) -> None:
    """Verify a synthetic test account without weakening the production flow."""
    db = database_module.SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).one()
        user.email_verified = True
        user.email_verified_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()
