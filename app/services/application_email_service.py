"""Transactional email notifications for human-triggered job application events.

Design invariants:
1. Human-in-the-loop only: invoked strictly after explicit Candidate submission or
   Recruiter status transition commits. Never coupled to AI matching/ranking scores.
2. PII minimization: function signatures accept only minimal primitive strings
   (never phone, address, CV filenames, CV content, or candidate email to recruiter).
3. Fault isolation: all delivery errors are caught and logged without raising.
"""

import html
import logging
import re
from dataclasses import dataclass

from app.core.config import settings
from app.models.application import JobApplicationStatus
from app.models.job import JobStatus
from app.services.email_service import EmailService


logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")


def _clean_text(value: str | None, fallback: str) -> str:
    if not value:
        return fallback
    without_tags = _HTML_TAG_RE.sub("", value)
    normalized = " ".join(without_tags.split())
    return normalized or fallback


def _frontend_url(path: str) -> str:
    base = settings.FRONTEND_BASE_URL.rstrip("/")
    clean_path = path if path.startswith("/") else f"/{path}"
    return f"{base}{clean_path}"


@dataclass(frozen=True)
class _StatusEmailSpec:
    subject_prefix: str
    badge_label: str
    badge_bg: str
    badge_fg: str
    lead_template: str
    detail_note: str


_STATUS_SPECS: dict[JobApplicationStatus, _StatusEmailSpec] = {
    JobApplicationStatus.REVIEWING: _StatusEmailSpec(
        subject_prefix="[GJob] Cập nhật đơn ứng tuyển",
        badge_label="Đang xem xét",
        badge_bg="#DBEAFE",
        badge_fg="#1D4ED8",
        lead_template=(
            "Nhà tuyển dụng {company_name} đã chuyển trạng thái đơn ứng tuyển của bạn "
            "cho vị trí {job_title} sang Đang xem xét."
        ),
        detail_note="Bạn có thể theo dõi lịch sử cập nhật đơn ứng tuyển trực tiếp trên GJob.",
    ),
    JobApplicationStatus.SHORTLISTED: _StatusEmailSpec(
        subject_prefix="[GJob] Cập nhật đơn ứng tuyển",
        badge_label="Danh sách ngắn",
        badge_bg="#CCFBF1",
        badge_fg="#0F766E",
        lead_template=(
            "Nhà tuyển dụng {company_name} đã cập nhật trạng thái đơn ứng tuyển của bạn "
            "cho vị trí {job_title} sang Danh sách ngắn (Danh sách ưu tiên)."
        ),
        detail_note=(
            "Nếu cần trao đổi thêm về các bước tiếp theo, nhà tuyển dụng có thể liên hệ với bạn."
        ),
    ),
    JobApplicationStatus.HIRED: _StatusEmailSpec(
        subject_prefix="[GJob] Cập nhật trạng thái Đã tuyển",
        badge_label="Đã tuyển",
        badge_bg="#D1FAE5",
        badge_fg="#047857",
        lead_template=(
            "Nhà tuyển dụng {company_name} đã cập nhật trạng thái đơn ứng tuyển của bạn "
            "cho vị trí {job_title} sang Đã tuyển trên hệ thống GJob."
        ),
        detail_note=(
            "Các thủ tục tiếp nhận công việc chính thức (nếu có) sẽ do phía doanh nghiệp "
            "trao đổi trực tiếp với bạn."
        ),
    ),
    JobApplicationStatus.REJECTED: _StatusEmailSpec(
        subject_prefix="[GJob] Cập nhật đơn ứng tuyển",
        badge_label="Chưa được chọn",
        badge_bg="#F1F5F9",
        badge_fg="#475569",
        lead_template=(
            "Nhà tuyển dụng {company_name} đã cập nhật kết quả đơn ứng tuyển của bạn "
            "cho vị trí {job_title}: hồ sơ chưa được chọn trong đợt tuyển dụng này."
        ),
        detail_note="Cảm ơn bạn đã quan tâm tới cơ hội việc làm trên nền tảng GJob.",
    ),
}


def _render_html_card(
    *,
    greeting_name: str,
    badge_label: str,
    badge_bg: str,
    badge_fg: str,
    accent_color: str,
    lead_paragraph: str,
    detail_paragraph: str,
    cta_label: str,
    cta_url: str,
) -> str:
    esc_greeting = html.escape(greeting_name, quote=True)
    esc_badge = html.escape(badge_label, quote=True)
    esc_lead = html.escape(lead_paragraph, quote=True)
    esc_detail = html.escape(detail_paragraph, quote=True)
    esc_cta_label = html.escape(cta_label, quote=True)
    esc_cta_url = html.escape(cta_url, quote=True)

    return (
        '<!DOCTYPE html><html lang="vi"><body style="margin:0;padding:24px;'
        'background-color:#F4F5F5;font-family:Segoe UI,Roboto,Arial,sans-serif;color:#1E293B;">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0">'
        '<tr><td align="center">'
        '<table role="presentation" width="100%" style="max-width:560px;background:#FFFFFF;'
        'border-radius:14px;border:1px solid #E2E8F0;overflow:hidden;" cellspacing="0" cellpadding="0">'
        f'<tr><td style="padding:20px 28px;border-bottom:1px solid #F1F5F9;">'
        f'<span style="font-size:18px;font-weight:700;color:{accent_color};">GJob</span>'
        '</td></tr>'
        '<tr><td style="padding:28px;">'
        f'<div style="display:inline-block;padding:4px 12px;border-radius:999px;'
        f'background-color:{badge_bg};color:{badge_fg};font-size:12px;font-weight:700;'
        f'margin-bottom:16px;">{esc_badge}</div>'
        f'<p style="margin:0 0 12px;font-size:15px;line-height:1.6;">Xin chào <strong>{esc_greeting}</strong>,</p>'
        f'<p style="margin:0 0 12px;font-size:15px;line-height:1.6;">{esc_lead}</p>'
        f'<p style="margin:0 0 24px;font-size:14px;line-height:1.6;color:#475569;">{esc_detail}</p>'
        f'<a href="{esc_cta_url}" style="display:inline-block;padding:11px 20px;border-radius:8px;'
        f'background-color:{accent_color};color:#FFFFFF;text-decoration:none;font-size:14px;font-weight:600;">'
        f'{esc_cta_label}</a>'
        '</td></tr>'
        '<tr><td style="padding:16px 28px;background-color:#F8FAFC;border-top:1px solid #F1F5F9;'
        'font-size:12px;color:#64748B;line-height:1.5;">'
        'Đây là email thông báo tự động từ hệ thống GJob dựa trên thao tác cập nhật đơn ứng tuyển.'
        '</td></tr>'
        '</table>'
        '</td></tr></table></body></html>'
    )


class ApplicationEmailService:
    def __init__(self, email_service: EmailService | None = None) -> None:
        self.email_service = email_service or EmailService()

    def send_application_submitted_emails(
        self,
        *,
        application_id: str,
        candidate_email: str,
        candidate_name: str | None,
        job_title: str,
        company_name: str,
        recruiter_email: str | None = None,
    ) -> dict[str, bool]:
        """Send confirmation email to Candidate and new-applicant alert to Recruiter."""
        results = {"candidate": False, "recruiter": False}

        clean_candidate_name = _clean_text(candidate_name, "bạn")
        clean_job_title = _clean_text(job_title, "tin tuyển dụng")
        clean_company_name = _clean_text(company_name, "nhà tuyển dụng")
        candidate_link = _frontend_url(f"/candidate/applications/{application_id}")

        candidate_subject = f"[GJob] Xác nhận nộp đơn ứng tuyển: {clean_job_title}"
        candidate_lead = (
            f"Hệ thống GJob ghi nhận bạn đã nộp đơn ứng tuyển vào vị trí "
            f"{clean_job_title} của {clean_company_name}."
        )
        candidate_detail = (
            "Trạng thái hiện tại: Đã ứng tuyển (Đang chờ xem xét). "
            "Bạn sẽ nhận được thông báo khi nhà tuyển dụng cập nhật trạng thái đơn."
        )
        candidate_text = (
            f"Xin chào {clean_candidate_name},\n\n"
            f"{candidate_lead}\n"
            f"{candidate_detail}\n\n"
            f"Xem chi tiết đơn ứng tuyển:\n{candidate_link}\n"
        )
        candidate_html = _render_html_card(
            greeting_name=clean_candidate_name,
            badge_label="Đã ứng tuyển · Đang chờ xem xét",
            badge_bg="#CCFBF1",
            badge_fg="#0F766E",
            accent_color="#15999B",
            lead_paragraph=candidate_lead,
            detail_paragraph=candidate_detail,
            cta_label="Xem đơn ứng tuyển",
            cta_url=candidate_link,
        )

        try:
            results["candidate"] = self.email_service.send_email(
                to_email=candidate_email,
                subject=candidate_subject,
                text=candidate_text,
                html=candidate_html,
            )
        except Exception:
            logger.exception("Candidate application confirmation email failed unexpectedly.")

        if recruiter_email and recruiter_email.strip():
            applicant_display = _clean_text(candidate_name, "Một ứng viên")
            recruiter_link = _frontend_url(f"/recruiter/applications/{application_id}")
            recruiter_subject = f"[GJob] Đơn ứng tuyển mới: {clean_job_title}"
            recruiter_lead = (
                f"Ứng viên {applicant_display} vừa nộp đơn ứng tuyển vào vị trí "
                f"{clean_job_title} của doanh nghiệp bạn trên GJob."
            )
            recruiter_detail = (
                "Vui lòng truy cập Recruiter Center để xem hồ sơ chi tiết và xử lý đơn ứng tuyển."
            )
            recruiter_text = (
                f"Xin chào {clean_company_name},\n\n"
                f"{recruiter_lead}\n"
                f"{recruiter_detail}\n\n"
                f"Xem đơn ứng tuyển trong Recruiter Center:\n{recruiter_link}\n"
            )
            recruiter_html = _render_html_card(
                greeting_name=clean_company_name,
                badge_label="Đơn ứng tuyển mới",
                badge_bg="#F1F5F9",
                badge_fg="#1C1C1C",
                accent_color="#1C1C1C",
                lead_paragraph=recruiter_lead,
                detail_paragraph=recruiter_detail,
                cta_label="Xem đơn ứng tuyển",
                cta_url=recruiter_link,
            )
            try:
                results["recruiter"] = self.email_service.send_email(
                    to_email=recruiter_email,
                    subject=recruiter_subject,
                    text=recruiter_text,
                    html=recruiter_html,
                )
            except Exception:
                logger.exception("Recruiter new-applicant email failed unexpectedly.")

        return results

    def send_application_status_changed_email(
        self,
        *,
        application_id: str,
        candidate_email: str,
        candidate_name: str | None,
        job_title: str,
        company_name: str,
        status: JobApplicationStatus | str,
    ) -> bool:
        """Send neutral status-update email to Candidate after Recruiter action commits."""
        try:
            normalized_status = (
                status
                if isinstance(status, JobApplicationStatus)
                else JobApplicationStatus(str(status))
            )
        except ValueError:
            logger.warning("Skipped application status email for unsupported status: %s", status)
            return False

        spec = _STATUS_SPECS.get(normalized_status)
        if spec is None:
            return False

        clean_candidate_name = _clean_text(candidate_name, "bạn")
        clean_job_title = _clean_text(job_title, "tin tuyển dụng")
        clean_company_name = _clean_text(company_name, "nhà tuyển dụng")
        candidate_link = _frontend_url(f"/candidate/applications/{application_id}")

        subject = f"{spec.subject_prefix}: {clean_job_title}"
        lead = spec.lead_template.format(
            company_name=clean_company_name,
            job_title=clean_job_title,
        )
        text = (
            f"Xin chào {clean_candidate_name},\n\n"
            f"Trạng thái mới: {spec.badge_label}\n"
            f"{lead}\n"
            f"{spec.detail_note}\n\n"
            f"Xem chi tiết đơn ứng tuyển:\n{candidate_link}\n"
        )
        html_body = _render_html_card(
            greeting_name=clean_candidate_name,
            badge_label=spec.badge_label,
            badge_bg=spec.badge_bg,
            badge_fg=spec.badge_fg,
            accent_color="#15999B",
            lead_paragraph=lead,
            detail_paragraph=spec.detail_note,
            cta_label="Xem đơn ứng tuyển",
            cta_url=candidate_link,
        )

        try:
            return self.email_service.send_email(
                to_email=candidate_email,
                subject=subject,
                text=text,
                html=html_body,
            )
        except Exception:
            logger.exception("Candidate application status email failed unexpectedly.")
            return False

    def send_recruiter_job_moderation_email(
        self,
        *,
        job_id: str,
        recruiter_email: str,
        company_name: str | None,
        job_title: str,
        status: JobStatus | str,
    ) -> bool:
        """Send neutral moderation outcome email to Recruiter after Admin approve/reject commits."""
        try:
            normalized_status = (
                status if isinstance(status, JobStatus) else JobStatus(str(status))
            )
        except ValueError:
            logger.warning("Skipped job moderation email for unsupported status: %s", status)
            return False

        if normalized_status not in (JobStatus.APPROVED, JobStatus.REJECTED):
            return False

        clean_company = _clean_text(company_name, "Quý doanh nghiệp")
        clean_job_title = _clean_text(job_title, "tin tuyển dụng")
        recruiter_job_link = _frontend_url(f"/recruiter/jobs/{job_id}")

        if normalized_status is JobStatus.APPROVED:
            subject = f"[GJob] Tin tuyển dụng đã được duyệt: {clean_job_title}"
            badge_label = "Đang hiển thị"
            badge_bg = "#D1FAE5"
            badge_fg = "#047857"
            lead = (
                f"Ban quản trị GJob đã phê duyệt tin tuyển dụng {clean_job_title} "
                f"của {clean_company}."
            )
            detail = (
                "Tin tuyển dụng hiện đã được hiển thị công khai trên hệ thống GJob "
                "và sẵn sàng tiếp nhận đơn ứng tuyển."
            )
            cta_label = "Xem tin tuyển dụng"
        else:
            subject = f"[GJob] Cập nhật kiểm duyệt tin tuyển dụng: {clean_job_title}"
            badge_label = "Chưa được duyệt"
            badge_bg = "#FEE2E2"
            badge_fg = "#B91C1C"
            lead = (
                f"Ban quản trị GJob đã cập nhật kết quả kiểm duyệt cho tin tuyển dụng "
                f"{clean_job_title} của {clean_company}: tin đăng chưa được phê duyệt hiển thị."
            )
            detail = (
                "Bạn có thể kiểm tra lại nội dung tin đăng trong Recruiter Center để chỉnh sửa "
                "hoặc đăng tin mới phù hợp với quy chuẩn nội dung trên GJob."
            )
            cta_label = "Mở chi tiết tin đăng"

        text = (
            f"Xin chào {clean_company},\n\n"
            f"Trạng thái tin đăng: {badge_label}\n"
            f"{lead}\n"
            f"{detail}\n\n"
            f"{cta_label}:\n{recruiter_job_link}\n"
        )
        html_body = _render_html_card(
            greeting_name=clean_company,
            badge_label=badge_label,
            badge_bg=badge_bg,
            badge_fg=badge_fg,
            accent_color="#1C1C1C",
            lead_paragraph=lead,
            detail_paragraph=detail,
            cta_label=cta_label,
            cta_url=recruiter_job_link,
        )

        try:
            return self.email_service.send_email(
                to_email=recruiter_email,
                subject=subject,
                text=text,
                html=html_body,
            )
        except Exception:
            logger.exception("Recruiter job moderation email failed unexpectedly.")
            return False
