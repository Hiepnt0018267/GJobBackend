import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictError
from app.models.connect import (
    ConnectConversation,
    ConnectConversationStatus,
    ConnectMessage,
)
from app.models.user import User, UserRole
from app.repositories.connect_repository import ConnectRepository
from app.repositories.recruiter_talent_repository import RecruiterTalentRepository
from app.schemas.connect import (
    ConnectApplicationContext,
    ConnectCandidateContext,
    ConnectConversationItem,
    ConnectConversationListResponse,
    ConnectInboxFilter,
    ConnectJobContext,
    ConnectMarkReadResponse,
    ConnectMessageAttachment,
    ConnectMessageListResponse,
    ConnectMessageResponse,
    ConnectOutreachRequest,
    ConnectOutreachStatusResponse,
    ConnectRecruiterContext,
    ConnectRespondAction,
    ConnectUnreadCountResponse,
)
from app.schemas.subscription import RecruiterFeature
from app.services.connect_attachment_storage import (
    IMAGE_MIME_TYPES,
    delete_connect_attachment,
    resolve_connect_attachment_path,
    save_connect_attachment,
)
from app.services.email_service import EmailService
from app.services.recruiter_entitlement_service import RecruiterEntitlementService
from app.services.recruiter_talent_service import (
    _extract_cv_skills,
    _extract_experience_highlights,
    _extract_safe_city_location,
    _fold_vi,
)


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OutreachResult:
    conversation: ConnectConversationItem
    message: ConnectMessageResponse
    candidate_email: str
    candidate_name: str
    company_name: str
    recruiter_name: str


def send_connect_invite_email_background(
    *,
    to_email: str,
    candidate_name: str,
    company_name: str,
    recruiter_name: str,
    conversation_id: uuid.UUID,
    initial_preview: str,
) -> None:
    try:
        base_url = settings.FRONTEND_BASE_URL.rstrip("/")
        link = f"{base_url}/candidate/connect?conversation={conversation_id}"
        EmailService().send_email(
            to_email=to_email,
            subject=f"GJob Connect - {company_name} muốn kết nối với bạn",
            text=(
                f"Chào {candidate_name},\n\n"
                f"Nhà tuyển dụng {recruiter_name} ({company_name}) vừa gửi lời mời kết nối với bạn trên GJob Connect:\n"
                f"\"{initial_preview}\"\n\n"
                f"Xem lời mời và phản hồi (Đồng ý hoặc Từ chối) tại:\n{link}\n\n"
                "Email và số điện thoại của bạn luôn được bảo vệ cho tới khi bạn chủ động trao đổi.\n"
                "— Đội ngũ GJob"
            ),
        )
    except Exception:
        logger.warning("Connect invite background email failed for conv=%s", conversation_id)


class ConnectService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = ConnectRepository(db)
        self.talent_repo = RecruiterTalentRepository(db)

    @staticmethod
    def _build_conversation_item(
        conv: ConnectConversation,
        viewer_role: UserRole,
        unread_count: int = 0,
    ) -> ConnectConversationItem:
        recruiter = conv.recruiter
        recruiter_profile = recruiter.recruiter_profile
        company_name = (
            recruiter_profile.company_name
            if recruiter_profile is not None and recruiter_profile.company_name
            else recruiter.full_name
        )
        company_logo = (
            recruiter_profile.company_logo_url if recruiter_profile is not None else None
        )
        company_id = recruiter_profile.id if recruiter_profile is not None else None

        candidate = conv.candidate
        pub_profile = candidate.public_profile
        active_cv = conv.cv or (pub_profile.public_cv if pub_profile is not None else None)
        is_public = bool(pub_profile is not None and pub_profile.is_public and pub_profile.public_cv is not None)

        headline = None
        location = None
        skills: list[str] = []
        if active_cv is not None:
            exps, _ = _extract_experience_highlights(active_cv, limit=1)
            headline = (exps[0].position if exps else None) or active_cv.title
            skills = _extract_cv_skills(active_cv, limit=8)
            if pub_profile is not None:
                location = _extract_safe_city_location(pub_profile, active_cv)
        elif pub_profile is not None:
            headline = pub_profile.headline

        recruiter_ctx = ConnectRecruiterContext(
            recruiter_id=recruiter.id,
            full_name=recruiter.full_name,
            company_id=company_id,
            company_name=company_name,
            company_logo_url=company_logo,
        )
        candidate_ctx = ConnectCandidateContext(
            candidate_id=candidate.id,
            full_name=candidate.full_name,
            headline=headline,
            location=location,
            skills=skills,
            public_cv_id=active_cv.id if active_cv is not None else None,
            public_cv_title=active_cv.title if active_cv is not None else None,
            is_public=is_public,
        )

        job_ctx = None
        if conv.job is not None:
            job_ctx = ConnectJobContext(
                id=conv.job.id,
                title=conv.job.title,
                company_name=conv.job.company_name,
                location=conv.job.location,
                salary_min=conv.job.salary_min,
                salary_max=conv.job.salary_max,
                salary_fixed=conv.job.salary_fixed,
                salary_type=conv.job.salary_type,
                salary_currency=conv.job.salary_currency,
                status=conv.job.status,
            )

        app_ctx = None
        if conv.application is not None:
            app_ctx = ConnectApplicationContext(
                id=conv.application.id,
                status=conv.application.status.value,
                created_at=conv.application.created_at,
            )

        if viewer_role == UserRole.CANDIDATE:
            counterpart_name = company_name
            counterpart_subtitle = (
                conv.job.title if conv.job is not None else f"HR · {recruiter.full_name}"
            )
            counterpart_logo = company_logo
        else:
            counterpart_name = candidate.full_name
            counterpart_subtitle = headline or (conv.job.title if conv.job is not None else "Ứng viên")
            counterpart_logo = None

        return ConnectConversationItem(
            id=conv.id,
            source_type=conv.source_type,
            status=conv.status,
            recruiter_id=conv.recruiter_id,
            candidate_id=conv.candidate_id,
            counterpart_name=counterpart_name,
            counterpart_subtitle=counterpart_subtitle,
            counterpart_logo_url=counterpart_logo,
            recruiter=recruiter_ctx,
            candidate=candidate_ctx,
            job=job_ctx,
            application=app_ctx,
            last_message_preview=conv.last_message_preview,
            last_message_at=conv.last_message_at,
            last_message_sender_id=conv.last_message_sender_id,
            unread_count=unread_count,
            responded_at=conv.responded_at,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )

    @staticmethod
    def _to_message_response(msg: ConnectMessage) -> ConnectMessageResponse:
        attachment: ConnectMessageAttachment | None = None
        if msg.attachment_storage_key and msg.attachment_filename and msg.attachment_mime_type:
            attachment = ConnectMessageAttachment(
                filename=msg.attachment_filename,
                mime_type=msg.attachment_mime_type,
                size=msg.attachment_size or 0,
                is_image=msg.attachment_mime_type in IMAGE_MIME_TYPES,
            )
        return ConnectMessageResponse(
            id=msg.id,
            conversation_id=msg.conversation_id,
            sender_id=msg.sender_id,
            sender_role=msg.sender.role,
            sender_name=msg.sender.full_name,
            content=msg.content,
            attachment=attachment,
            read_at=msg.read_at,
            created_at=msg.created_at,
        )

    def _get_participant_conversation(
        self, user: User, conversation_id: uuid.UUID
    ) -> ConnectConversation:
        conv = self.repo.get_conversation_by_id(conversation_id)
        if conv is None or user.id not in (conv.recruiter_id, conv.candidate_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy cuộc trò chuyện.",
            )
        return conv

    def get_unread_summary(self, user: User) -> ConnectUnreadCountResponse:
        unread, pending = self.repo.count_unread_and_pending(user.id, user.role)
        return ConnectUnreadCountResponse(unread_count=unread, pending_count=pending)

    def get_outreach_status(
        self, recruiter: User, candidate_id: uuid.UUID
    ) -> ConnectOutreachStatusResponse:
        RecruiterEntitlementService(self.db).require_feature(
            recruiter, RecruiterFeature.TALENT_SEARCH_CONNECT
        )
        existing = self.repo.get_outreach_pair(recruiter.id, candidate_id)
        if existing is None:
            return ConnectOutreachStatusResponse(exists=False)
        return ConnectOutreachStatusResponse(
            exists=True,
            conversation_id=existing.id,
            status=existing.status,
        )

    def create_outreach(
        self, recruiter: User, payload: ConnectOutreachRequest
    ) -> OutreachResult:
        RecruiterEntitlementService(self.db).require_feature(
            recruiter, RecruiterFeature.TALENT_SEARCH_CONNECT
        )

        public_profile = self.talent_repo.get_public_profile_by_candidate_id(
            payload.candidate_id
        )
        if public_profile is None or public_profile.public_cv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ứng viên không tồn tại hoặc đã tắt công khai CV.",
            )

        if payload.job_id is not None:
            owned_job = self.repo.get_recruiter_job(recruiter.id, payload.job_id)
            if owned_job is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Không tìm thấy tin tuyển dụng thuộc tài khoản của bạn.",
                )

        existing = self.repo.get_outreach_pair(recruiter.id, payload.candidate_id)
        if existing is not None:
            if existing.status == ConnectConversationStatus.DECLINED:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Ứng viên đã từ chối lời mời kết nối trước đó.",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Bạn đã gửi lời mời hoặc đang kết nối với ứng viên này.",
            )

        try:
            conv, msg = self.repo.create_outreach_conversation(
                recruiter_id=recruiter.id,
                candidate_id=payload.candidate_id,
                cv_id=public_profile.public_cv.id,
                job_id=payload.job_id,
                initial_message=payload.initial_message,
            )
        except IntegrityError as exc:
            self.db.rollback()
            concurrent = self.repo.get_outreach_pair(recruiter.id, payload.candidate_id)
            if concurrent is not None and concurrent.status == ConnectConversationStatus.DECLINED:
                raise ConflictError("Ứng viên đã từ chối lời mời kết nối trước đó.") from exc
            raise ConflictError("Bạn đã gửi lời mời hoặc đang kết nối với ứng viên này.") from exc
        item = self._build_conversation_item(conv, UserRole.RECRUITER, unread_count=0)
        msg_res = self._to_message_response(msg)
        company_name = item.recruiter.company_name

        return OutreachResult(
            conversation=item,
            message=msg_res,
            candidate_email=public_profile.user.email,
            candidate_name=public_profile.user.full_name,
            company_name=company_name,
            recruiter_name=recruiter.full_name,
        )

    def open_from_application(
        self, current_user: User, application_id: uuid.UUID
    ) -> ConnectConversationItem:
        app = self.repo.get_application_with_job(application_id)
        if app is None or app.job is None or app.job.recruiter_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy đơn ứng tuyển.",
            )
        if current_user.id not in (app.candidate_id, app.job.recruiter_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy đơn ứng tuyển.",
            )

        existing = self.repo.get_by_application_id(application_id)
        if existing is not None:
            unread_map = self.repo.get_unread_counts_by_conversation(
                current_user.id, [existing.id]
            )
            return self._build_conversation_item(
                existing, current_user.role, unread_count=unread_map.get(existing.id, 0)
            )

        try:
            conv = self.repo.create_application_conversation(
                recruiter_id=app.job.recruiter_id,
                candidate_id=app.candidate_id,
                application_id=app.id,
                job_id=app.job_id,
                cv_id=app.cv_id,
            )
        except IntegrityError as exc:
            self.db.rollback()
            concurrent = self.repo.get_by_application_id(application_id)
            if concurrent is not None:
                unread_map = self.repo.get_unread_counts_by_conversation(
                    current_user.id, [concurrent.id]
                )
                return self._build_conversation_item(
                    concurrent, current_user.role, unread_count=unread_map.get(concurrent.id, 0)
                )
            raise ConflictError("Cuộc trò chuyện đang được khởi tạo, vui lòng thử lại.") from exc
        return self._build_conversation_item(conv, current_user.role, unread_count=0)

    def list_conversations(
        self,
        user: User,
        *,
        inbox_filter: ConnectInboxFilter = ConnectInboxFilter.all,
        search: str | None = None,
    ) -> ConnectConversationListResponse:
        conversations = self.repo.list_conversations_for_user(user.id, user.role)
        unread_map = self.repo.get_unread_counts_by_conversation(
            user.id, [c.id for c in conversations]
        )

        all_items = [
            self._build_conversation_item(c, user.role, unread_count=unread_map.get(c.id, 0))
            for c in conversations
        ]
        unread_total = sum(item.unread_count for item in all_items)
        pending_count = sum(
            1 for item in all_items if item.status == ConnectConversationStatus.PENDING
        )

        filtered = all_items
        if inbox_filter == ConnectInboxFilter.pending:
            filtered = [
                item for item in filtered if item.status == ConnectConversationStatus.PENDING
            ]
        elif inbox_filter == ConnectInboxFilter.unread:
            filtered = [item for item in filtered if item.unread_count > 0]

        if search and search.strip():
            folded = _fold_vi(search)
            filtered = [
                item
                for item in filtered
                if folded in _fold_vi(
                    " ".join(
                        part
                        for part in (
                            item.counterpart_name,
                            item.counterpart_subtitle,
                            item.recruiter.full_name,
                            item.recruiter.company_name,
                            item.candidate.full_name,
                            item.job.title if item.job else None,
                            item.last_message_preview,
                        )
                        if part
                    )
                )
            ]

        return ConnectConversationListResponse(
            items=filtered,
            total=len(filtered),
            unread_total=unread_total,
            pending_count=pending_count,
        )

    def list_messages(
        self, user: User, conversation_id: uuid.UUID, *, limit: int = 100
    ) -> ConnectMessageListResponse:
        conv = self._get_participant_conversation(user, conversation_id)
        unread_map = self.repo.get_unread_counts_by_conversation(user.id, [conv.id])
        messages, has_more = self.repo.list_messages(conv.id, limit=limit)
        return ConnectMessageListResponse(
            conversation=self._build_conversation_item(
                conv, user.role, unread_count=unread_map.get(conv.id, 0)
            ),
            items=[self._to_message_response(m) for m in messages],
            has_more=has_more,
        )

    def respond_to_invite(
        self,
        candidate: User,
        conversation_id: uuid.UUID,
        action: ConnectRespondAction,
    ) -> ConnectConversationItem:
        conv = self._get_participant_conversation(candidate, conversation_id)
        if conv.candidate_id != candidate.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Chỉ ứng viên mới có thể phản hồi lời mời kết nối.",
            )
        if conv.status != ConnectConversationStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Lời mời kết nối này đã được xử lý trước đó.",
            )

        new_status = (
            ConnectConversationStatus.ACCEPTED
            if action == ConnectRespondAction.ACCEPT
            else ConnectConversationStatus.DECLINED
        )
        updated = self.repo.update_status(conv, new_status)
        unread_map = self.repo.get_unread_counts_by_conversation(candidate.id, [updated.id])
        return self._build_conversation_item(
            updated, candidate.role, unread_count=unread_map.get(updated.id, 0)
        )

    def send_message(
        self, user: User, conversation_id: uuid.UUID, content: str
    ) -> tuple[ConnectConversationItem, ConnectMessageResponse, uuid.UUID]:
        conv = self._get_participant_conversation(user, conversation_id)
        if conv.status == ConnectConversationStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cần ứng viên đồng ý kết nối trước khi gửi thêm tin nhắn.",
            )
        if conv.status != ConnectConversationStatus.ACCEPTED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cuộc trò chuyện này đã đóng, không thể gửi thêm tin nhắn.",
            )

        updated_conv, msg = self.repo.add_message(conv, user.id, content)
        recipient_id = (
            updated_conv.candidate_id
            if user.id == updated_conv.recruiter_id
            else updated_conv.recruiter_id
        )
        conv_item = self._build_conversation_item(updated_conv, user.role, unread_count=0)
        msg_res = self._to_message_response(msg)
        return conv_item, msg_res, recipient_id

    def send_attachment_message(
        self,
        user: User,
        conversation_id: uuid.UUID,
        *,
        raw_filename: str | None,
        payload: bytes,
        content: str = "",
    ) -> tuple[ConnectConversationItem, ConnectMessageResponse, uuid.UUID]:
        conv = self._get_participant_conversation(user, conversation_id)
        if conv.status == ConnectConversationStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cần ứng viên đồng ý kết nối trước khi gửi tệp đính kèm.",
            )
        if conv.status != ConnectConversationStatus.ACCEPTED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cuộc trò chuyện này đã đóng, không thể gửi tệp đính kèm.",
            )

        cleaned_content = (content or "").strip()
        if len(cleaned_content) > 3000:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Nội dung chú thích không được vượt quá 3000 ký tự.",
            )

        stored = save_connect_attachment(conv.id, raw_filename, payload)
        is_image = stored.mime_type in IMAGE_MIME_TYPES
        preview = (
            cleaned_content
            if cleaned_content
            else f"[{'Hình ảnh' if is_image else 'Tệp đính kèm'}] {stored.filename}"
        )

        try:
            updated_conv, msg = self.repo.add_message(
                conv,
                user.id,
                cleaned_content,
                attachment_storage_key=stored.storage_key,
                attachment_filename=stored.filename,
                attachment_mime_type=stored.mime_type,
                attachment_size=stored.size,
                preview_override=preview,
            )
        except Exception:
            delete_connect_attachment(stored.storage_key)
            raise

        recipient_id = (
            updated_conv.candidate_id
            if user.id == updated_conv.recruiter_id
            else updated_conv.recruiter_id
        )
        conv_item = self._build_conversation_item(updated_conv, user.role, unread_count=0)
        msg_res = self._to_message_response(msg)
        return conv_item, msg_res, recipient_id

    def get_attachment_file(
        self,
        user: User,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
    ) -> tuple[ConnectMessage, Path]:
        self._get_participant_conversation(user, conversation_id)
        msg = self.repo.get_message_by_id(conversation_id, message_id)
        if msg is None or not msg.attachment_storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy tệp đính kèm.",
            )
        file_path = resolve_connect_attachment_path(msg.attachment_storage_key)
        if file_path is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tệp đính kèm không còn tồn tại trên máy chủ.",
            )
        return msg, file_path

    def mark_read(
        self, user: User, conversation_id: uuid.UUID
    ) -> tuple[ConnectMarkReadResponse, uuid.UUID]:
        conv = self._get_participant_conversation(user, conversation_id)
        marked, read_at = self.repo.mark_conversation_read(conv.id, user.id)
        other_user_id = (
            conv.candidate_id if user.id == conv.recruiter_id else conv.recruiter_id
        )
        return (
            ConnectMarkReadResponse(
                conversation_id=conv.id,
                marked_count=marked,
                read_at=read_at,
            ),
            other_user_id,
        )
