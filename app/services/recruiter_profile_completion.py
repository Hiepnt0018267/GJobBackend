from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User


REQUIRED_RECRUITER_PROFILE_FIELDS = (
    "phone",
    "company_name",
    "company_description",
    "company_address",
    "industry",
    "company_size",
)


def missing_recruiter_profile_fields(
    user: User,
    profile: RecruiterProfile | None,
) -> list[str]:
    missing: list[str] = []
    for field in REQUIRED_RECRUITER_PROFILE_FIELDS:
        value = getattr(user, field, None) if field == "phone" else getattr(profile, field, None)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(field)
    return missing

