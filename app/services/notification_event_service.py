import re
import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.models.application import JobApplicationStatus
from app.models.notification import NotificationTargetType, NotificationType
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService


_HTML_TAG_PATTERN = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")
_SCRIPT_STYLE_PATTERN = re.compile(r"<\s*(script|style)[^>]*>.*?<\s*/\s*\1\s*>", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class NotificationCopy:
    title: str
    message: str


_APPLICATION_STATUS_COPY: dict[JobApplicationStatus, tuple[str, str]] = {
    JobApplicationStatus.REVIEWING: (
        "Hồ sơ đang được xem xét",
        "Nhà tuyển dụng đang xem xét hồ sơ của bạn cho vị trí {job_title}.",
    ),
    JobApplicationStatus.SHORTLISTED: (
        "Hồ sơ đã vào danh sách ưu tiên",
        "Hồ sơ của bạn đã được đưa vào danh sách ưu tiên cho vị trí {job_title}.",
    ),
    JobApplicationStatus.REJECTED: (
        "Cập nhật hồ sơ ứng tuyển",
        "Hồ sơ của bạn chưa được chọn cho vị trí {job_title}.",
    ),
    JobApplicationStatus.HIRED: (
        "Chúc mừng bạn",
        "Bạn đã được chọn cho vị trí {job_title}.",
    ),
}


def _safe_job_title(job_title: str) -> str:
    plain_title = _HTML_TAG_PATTERN.sub("", job_title)
    plain_title = " ".join(plain_title.split())
    return plain_title or "tin tuyển dụng này"


def build_application_notification(
    notification_type: NotificationType,
    job_title: str,
    *,
    status: JobApplicationStatus | None = None,
) -> NotificationCopy:
    safe_title = _safe_job_title(job_title)
    if notification_type is NotificationType.APPLICATION_SUBMITTED:
        return NotificationCopy(
            title="Bạn có ứng viên mới",
            message=f"Có một ứng viên vừa nộp hồ sơ vào vị trí {safe_title}.",
        )
    if notification_type is NotificationType.APPLICATION_WITHDRAWN:
        return NotificationCopy(
            title="Ứng viên đã rút hồ sơ",
            message=f"Một ứng viên đã rút hồ sơ khỏi vị trí {safe_title}.",
        )
    if notification_type is NotificationType.APPLICATION_STATUS_CHANGED:
        if status not in _APPLICATION_STATUS_COPY:
            raise ValueError("unsupported application notification status")
        title, message_template = _APPLICATION_STATUS_COPY[status]
        return NotificationCopy(
            title=title,
            message=message_template.format(job_title=safe_title),
        )
    raise ValueError("unsupported application notification type")


def build_registration_notification(
    notification_type: NotificationType,
) -> NotificationCopy:
    if notification_type is NotificationType.CANDIDATE_REGISTERED:
        return NotificationCopy(
            title="Ứng viên mới đăng ký",
            message="Có một tài khoản ứng viên mới vừa đăng ký.",
        )
    if notification_type is NotificationType.RECRUITER_REGISTERED:
        return NotificationCopy(
            title="Nhà tuyển dụng mới đăng ký",
            message="Có một tài khoản nhà tuyển dụng mới vừa đăng ký.",
        )
    raise ValueError("unsupported registration notification type")


def build_job_notification(
    notification_type: NotificationType,
    job_title: str,
    *,
    pending_source: Literal["create", "update"] | None = None,
) -> NotificationCopy:
    safe_title = _safe_job_title(job_title)
    if notification_type is NotificationType.JOB_PENDING_REVIEW:
        if pending_source == "create":
            return NotificationCopy(
                title="Có tin tuyển dụng mới chờ duyệt",
                message="Nhà tuyển dụng vừa đăng một tin tuyển dụng mới cần được xét duyệt.",
            )
        if pending_source == "update":
            return NotificationCopy(
                title="Tin tuyển dụng đã được chỉnh sửa",
                message="Một tin tuyển dụng vừa được chỉnh sửa và đang chờ xét duyệt lại.",
            )
        raise ValueError("pending job notification source is required")
    if notification_type is NotificationType.JOB_APPROVED:
        return NotificationCopy(
            title="Tin tuyển dụng đã được duyệt",
            message=f"Tin tuyển dụng {safe_title} đã được phê duyệt.",
        )
    if notification_type is NotificationType.JOB_REJECTED:
        return NotificationCopy(
            title="Tin tuyển dụng chưa được duyệt",
            message=f"Tin tuyển dụng {safe_title} đã bị từ chối.",
        )
    raise ValueError("unsupported job notification type")


def _sanitize_plain_text(value: str | None, max_length: int, fallback: str) -> str:
    if not value:
        return fallback
    clean = _SCRIPT_STYLE_PATTERN.sub("", value)
    clean = _HTML_TAG_PATTERN.sub("", clean)
    clean = " ".join(clean.split()).strip()
    if not clean:
        return fallback
    if len(clean) > max_length:
        clean = clean[:max_length].rstrip()
    return clean


def build_company_new_job_notification(
    company_name: str | None,
    job_title: str,
) -> NotificationCopy:
    safe_company = _sanitize_plain_text(company_name, max_length=100, fallback="Công ty")
    safe_title = _sanitize_plain_text(job_title, max_length=150, fallback="vị trí mới")
    title = f"{safe_company} vừa có việc làm mới"
    message = f"{safe_company} đang tuyển {safe_title}. Xem thông tin và ứng tuyển ngay."
    return NotificationCopy(
        title=title[:200],
        message=message[:2000],
    )


class NotificationEventService:
    """Creates domain notifications in the caller-owned transaction."""

    def __init__(self, db: Session) -> None:
        self.user_repository = UserRepository(db)
        self.notification_service = NotificationService(db)

    def _create_if_recipient_exists(
        self,
        recipient_user_id: uuid.UUID | None,
        notification_type: NotificationType,
        copy: NotificationCopy,
        target_type: NotificationTargetType,
        target_id: uuid.UUID,
    ) -> bool:
        if recipient_user_id is None:
            return False
        if self.user_repository.get_by_id(recipient_user_id) is None:
            return False
        self.notification_service.create_notification(
            recipient_user_id,
            notification_type,
            copy.title,
            copy.message,
            target_type,
            target_id,
        )
        return True

    def create_application_notification(
        self,
        recipient_user_id: uuid.UUID | None,
        notification_type: NotificationType,
        application_id: uuid.UUID,
        job_title: str,
        *,
        status: JobApplicationStatus | None = None,
    ) -> bool:
        return self._create_if_recipient_exists(
            recipient_user_id,
            notification_type,
            build_application_notification(
                notification_type, job_title, status=status
            ),
            NotificationTargetType.APPLICATION,
            application_id,
        )

    def create_registration_admin_notifications(
        self,
        notification_type: NotificationType,
        registered_user_id: uuid.UUID,
    ) -> int:
        copy = build_registration_notification(notification_type)
        return self.notification_service.create_notifications_for_existing_recipients(
            self.user_repository.list_active_admin_ids(),
            notification_type,
            copy.title,
            copy.message,
            NotificationTargetType.USER,
            registered_user_id,
        )

    def create_job_pending_review_admin_notifications(
        self,
        job_id: uuid.UUID,
        job_title: str,
        *,
        pending_source: Literal["create", "update"],
    ) -> int:
        notification_type = NotificationType.JOB_PENDING_REVIEW
        copy = build_job_notification(
            notification_type,
            job_title,
            pending_source=pending_source,
        )
        return self.notification_service.create_notifications_for_existing_recipients(
            self.user_repository.list_active_admin_ids(),
            notification_type,
            copy.title,
            copy.message,
            NotificationTargetType.JOB,
            job_id,
        )

    def create_job_notification(
        self,
        recipient_user_id: uuid.UUID | None,
        notification_type: NotificationType,
        job_id: uuid.UUID,
        job_title: str,
    ) -> bool:
        return self._create_if_recipient_exists(
            recipient_user_id,
            notification_type,
            build_job_notification(notification_type, job_title),
            NotificationTargetType.JOB,
            job_id,
        )

    def create_company_new_job_notifications(
        self,
        recipient_user_ids: list[uuid.UUID],
        company_name: str | None,
        job_id: uuid.UUID,
        job_title: str,
    ) -> int:
        if not recipient_user_ids:
            return 0
        copy = build_company_new_job_notification(company_name, job_title)
        unique_recipient_ids = list(dict.fromkeys(recipient_user_ids))
        return self.notification_service.bulk_create_company_new_job_notifications(
            recipient_user_ids=unique_recipient_ids,
            title=copy.title,
            message=copy.message,
            job_id=job_id,
        )

    def create_feedback_admin_notifications(
        self,
        feedback_id: uuid.UUID,
        topic: str,
        content: str,
        rating: int,
        sender_name: str | None = None,
    ) -> int:
        _topic_labels = {
            "CV_TOOL": "Công cụ tạo CV",
            "AI_MATCHING": "Tính năng AI Matching",
            "JOB_SEARCH": "Tìm kiếm và lọc việc làm",
            "JOB_NOTIFICATION": "Thông báo việc làm",
            "WEBSITE_UI_UX": "Giao diện / Trải nghiệm web",
            "OTHER": "Khác",
        }
        topic_label = _topic_labels.get(topic, topic)
        title = f"Góp ý sản phẩm: {topic_label}"
        sender_label = sender_name.strip() if sender_name and sender_name.strip() else "Khách vãng lai"
        safe_content = _sanitize_plain_text(content, max_length=500, fallback="Nội dung góp ý")
        message = f"{sender_label} ({rating}⭐): {safe_content}"
        return self.notification_service.create_notifications_for_existing_recipients(
            self.user_repository.list_active_admin_ids(),
            NotificationType.FEEDBACK_RECEIVED,
            title[:200],
            message[:2000],
            NotificationTargetType.FEEDBACK,
            feedback_id,
        )
