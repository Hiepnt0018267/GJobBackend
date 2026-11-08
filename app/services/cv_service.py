import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.cv import CV, CVSourceType
from app.models.cv_presentation import CVPresentation
from app.models.user import User
from app.repositories.cv_repository import CVRepository
from app.repositories.cv_extraction_repository import CVExtractionRepository
from app.services.cv_template_service import CVTemplateService
from app.schemas.cv import (
    CVCandidatePresentationOverrides,
    CVCreateRequest,
    CVContentUpdateRequest,
    CVListItem,
    CVListResponse,
    CVPresentationUpdateRequest,
    CVResponse,
    CVUpdateRequest,
)
from app.schemas.cv_template import CVTemplateThemeConfig
from app.services.cv_storage_service import CVFileValidationError, CVStorageService
from app.services.matching_fingerprint import fingerprint_cv
from app.services.matching_input_mapper import build_cv_matching_input


@dataclass(frozen=True)
class CVUpdateOutcome:
    cv: CV
    content_changed: bool
    presentation_changed: bool
    matching_changed: bool


class CVService:
    def __init__(self, db: Session) -> None:
        self.repository = CVRepository(db)
        self.extraction_repository = CVExtractionRepository(db)
        self.template_service = CVTemplateService(db)
        self.storage = CVStorageService()

    def _owned_or_404(self, user: User, cv_id: uuid.UUID) -> CV:
        cv = self.repository.get_for_candidate(cv_id, user.id)
        if cv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found.")
        return cv

    def list_cvs(self, user: User) -> CVListResponse:
        cvs = self.repository.list_for_candidate(user.id)
        uploaded_ids = [cv.id for cv in cvs if cv.source_type == CVSourceType.UPLOADED]
        readiness = self.extraction_repository.get_readiness_for_cvs(uploaded_ids)
        items: list[CVListItem] = []
        for cv in cvs:
            item = CVListItem.model_validate(cv)
            if cv.source_type == CVSourceType.BUILDER:
                items.append(
                    item.model_copy(
                        update={"is_matchable": True, "is_verified": False}
                    )
                )
                continue
            state = readiness.get(cv.id)
            items.append(
                item.model_copy(
                    update={
                        "extraction_status": state.latest_status if state else None,
                        "extraction_error_code": (
                            state.latest_error_code if state else None
                        ),
                        "is_matchable": bool(
                            state and (state.has_confirmed or state.has_successful)
                        ),
                        "is_verified": bool(state and state.has_confirmed),
                    }
                )
            )
        return CVListResponse(items=items, total=len(items))

    def get_cv(self, user: User, cv_id: uuid.UUID) -> CV:
        return self._owned_or_404(user, cv_id)

    def get_cv_response(self, user: User, cv_id: uuid.UUID) -> CVResponse:
        cv = self._owned_or_404(user, cv_id)
        response = CVResponse.model_validate(cv)
        if cv.source_type == CVSourceType.BUILDER:
            return response.model_copy(
                update={"is_matchable": True, "is_verified": False}
            )

        state = self.extraction_repository.get_readiness_for_cvs([cv.id]).get(cv.id)
        return response.model_copy(
            update={
                "extraction_status": state.latest_status if state else None,
                "extraction_error_code": state.latest_error_code if state else None,
                "is_matchable": bool(
                    state and (state.has_confirmed or state.has_successful)
                ),
                "is_verified": bool(state and state.has_confirmed),
            }
        )

    def create_cv(self, user: User, payload: CVCreateRequest) -> CV:
        template = self.template_service.require_active_template(payload.template_id)
        snapshot = CVTemplateThemeConfig.model_validate(template.theme_config).model_dump(mode="json")
        values = payload.model_dump(mode="json")
        values.pop("template_id")
        cv = CV(
            **values,
            candidate_id=user.id,
            is_default=not self.repository.has_for_candidate(user.id),
            presentation=CVPresentation(
                template_id=payload.template_id,
                template_config_snapshot=snapshot,
                candidate_overrides={},
            ),
        )
        self.repository.add(cv)
        self.repository.commit()
        return self.repository.refresh(cv)

    async def upload_cv(self, user: User, title: str, upload: UploadFile) -> CV:
        normalized_title = title.strip()
        if not normalized_title:
            await upload.close()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="CV title must not be blank.",
            )

        try:
            stored_file = await self.storage.store_upload(user.id, upload)
        except CVFileValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

        cv = CV(
            candidate_id=user.id,
            source_type=CVSourceType.UPLOADED,
            title=normalized_title,
            is_default=not self.repository.has_for_candidate(user.id),
            storage_key=stored_file.storage_key,
            original_filename=stored_file.original_filename,
            mime_type=stored_file.mime_type,
            file_size=stored_file.file_size,
            uploaded_at=datetime.now(timezone.utc),
        )
        self.repository.add(cv)
        try:
            self.repository.commit()
        except Exception:
            self.storage.delete_file(stored_file.storage_key)
            raise
        return self.repository.refresh(cv)

    def update_cv(
        self, user: User, cv_id: uuid.UUID, payload: CVUpdateRequest
    ) -> CV:
        """Compatibility wrapper for callers that only need the updated entity."""

        return self.update_cv_with_lifecycle(user, cv_id, payload).cv

    def update_cv_with_lifecycle(
        self, user: User, cv_id: uuid.UUID, payload: CVUpdateRequest
    ) -> CVUpdateOutcome:
        changes = payload.model_dump(exclude_unset=True, mode="json")
        return self._update_document(
            user,
            cv_id,
            changes,
            presentation_values=self._presentation_values(payload, changes),
        )

    def update_content(
        self, user: User, cv_id: uuid.UUID, payload: CVContentUpdateRequest
    ) -> CVUpdateOutcome:
        return self._update_document(
            user,
            cv_id,
            payload.model_dump(exclude_unset=True, mode="json"),
            presentation_values={},
        )

    def update_presentation(
        self,
        user: User,
        cv_id: uuid.UUID,
        payload: CVPresentationUpdateRequest,
    ) -> CVUpdateOutcome:
        raw = payload.model_dump(exclude_unset=True, mode="json")
        return self._update_document(
            user,
            cv_id,
            {},
            presentation_values=self._presentation_values(payload, raw),
        )

    @staticmethod
    def _presentation_values(payload, raw: dict) -> dict:
        values = {}
        for field in {
            "template_id",
            "locale",
            "primary_color",
            "secondary_color",
            "font_family",
            "font_scale",
            "section_spacing",
            "line_spacing",
            "heading_style",
            "section_visibility",
            "text_formatting",
            "reset_overrides",
        }:
            if field not in raw:
                continue
            values[field] = raw[field]
        return values

    def _update_document(
        self,
        user: User,
        cv_id: uuid.UUID,
        raw_changes: dict,
        *,
        presentation_values: dict,
    ) -> CVUpdateOutcome:
        cv = self.repository.get_for_candidate_for_update(cv_id, user.id)
        if cv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="CV not found."
            )
        presentation_fields = {
            "template_id",
            "locale",
            "primary_color",
            "secondary_color",
            "font_family",
            "font_scale",
            "section_spacing",
            "line_spacing",
            "heading_style",
            "section_visibility",
            "text_formatting",
            "reset_overrides",
        }
        content_changes = {
            key: value
            for key, value in raw_changes.items()
            if key not in presentation_fields
        }
        # Legacy payloads carry presentation values in raw_changes as well.
        for field in presentation_fields:
            content_changes.pop(field, None)
        changes = {**content_changes, **presentation_values}
        if not changes:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Provide at least one editable field.",
            )
        if cv.source_type == CVSourceType.UPLOADED and (
            set(content_changes) - {"title"} or presentation_values
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Uploaded CV files cannot be replaced or edited as Builder CV content.",
            )
        if presentation_values:
            if cv.source_type != CVSourceType.BUILDER or cv.presentation is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Builder CV presentation is unavailable.",
                )
            if presentation_values.get("template_id", object()) is None or presentation_values.get("locale", object()) is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Presentation identity fields cannot be null.",
                )
            selected_template = None
            if (
                "template_id" in presentation_values
                and presentation_values["template_id"] != str(cv.presentation.template_id)
            ):
                selected_template = self.template_service.require_active_template(
                    presentation_values["template_id"]
                )

        fingerprint_before = (
            fingerprint_cv(build_cv_matching_input(cv))
            if cv.source_type == CVSourceType.BUILDER
            else None
        )
        content_changed = False
        presentation_changed = False
        for field, value in content_changes.items():
            # JSONB section columns are non-null and an explicit null resets a section.
            if field == "personal_info" and value is None:
                value = {}
            elif field in {"educations", "experiences", "skills", "projects", "certificates", "languages"} and value is None:
                value = []
            if getattr(cv, field) != value:
                setattr(cv, field, value)
                content_changed = True
        if cv.presentation is not None and presentation_values:
            override_fields = {
                "primary_color",
                "secondary_color",
                "font_family",
                "font_scale",
                "section_spacing",
                "line_spacing",
                "heading_style",
                "section_visibility",
                "text_formatting",
            }
            template_changed = selected_template is not None
            if template_changed:
                new_snapshot = CVTemplateThemeConfig.model_validate(
                    selected_template.theme_config
                ).model_dump(mode="json")
                old_visibility = cv.presentation.candidate_overrides.get("section_visibility")
                old_text_formatting = cv.presentation.candidate_overrides.get("text_formatting")
                new_overrides = {}
                if isinstance(old_visibility, dict) and old_visibility:
                    new_overrides["section_visibility"] = old_visibility
                if isinstance(old_text_formatting, dict) and old_text_formatting:
                    new_overrides["text_formatting"] = old_text_formatting
                if cv.presentation.template_id != selected_template.id:
                    cv.presentation.template_id = selected_template.id
                    presentation_changed = True
                if cv.presentation.template_config_snapshot != new_snapshot:
                    cv.presentation.template_config_snapshot = new_snapshot
                    presentation_changed = True
            else:
                new_overrides = dict(cv.presentation.candidate_overrides or {})

            if presentation_values.get("reset_overrides") is True:
                new_overrides = {}

            for field in override_fields:
                if field not in presentation_values:
                    continue
                value = presentation_values[field]
                if value is None or (field == "section_visibility" and not value):
                    new_overrides.pop(field, None)
                else:
                    new_overrides[field] = value

            normalized_overrides = CVCandidatePresentationOverrides.model_validate(
                new_overrides
            ).model_dump(mode="json", exclude_none=True)
            if cv.presentation.candidate_overrides != normalized_overrides:
                cv.presentation.candidate_overrides = normalized_overrides
                presentation_changed = True

            if "locale" in presentation_values:
                locale = presentation_values["locale"]
                if cv.presentation.locale.value != locale:
                    cv.presentation.locale = locale
                    presentation_changed = True

        if not content_changed and not presentation_changed:
            self.repository.rollback()
            current = self._owned_or_404(user, cv_id)
            return CVUpdateOutcome(current, False, False, False)

        if content_changed:
            cv.content_version += 1
        if presentation_changed:
            cv.presentation.presentation_version += 1
        fingerprint_after = (
            fingerprint_cv(build_cv_matching_input(cv))
            if cv.source_type == CVSourceType.BUILDER
            else fingerprint_before
        )
        matching_changed = fingerprint_before != fingerprint_after
        self.repository.commit()
        return CVUpdateOutcome(
            self.repository.refresh(cv),
            content_changed,
            presentation_changed,
            matching_changed,
        )

    def set_default_cv(self, user: User, cv_id: uuid.UUID) -> CV:
        cv = self._owned_or_404(user, cv_id)
        self.repository.clear_default(user.id)
        cv.is_default = True
        self.repository.commit()
        return self.repository.refresh(cv)

    def delete_cv(self, user: User, cv_id: uuid.UUID) -> None:
        cv = self._owned_or_404(user, cv_id)
        was_default = cv.is_default
        storage_key = cv.storage_key
        photo_storage_key = cv.photo_storage_key
        try:
            self.repository.delete(cv)
            if was_default:
                replacement = self.repository.get_newest_for_candidate(user.id)
                if replacement is not None:
                    replacement.is_default = True
            self.repository.commit()
            self.storage.delete_file(storage_key)
            self.storage.delete_file(photo_storage_key)
        except IntegrityError as exc:
            self.repository.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="CV is used by an application and cannot be deleted.",
            ) from exc

    def get_uploaded_file_path(self, cv: CV):
        if cv.source_type != CVSourceType.UPLOADED:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This CV does not have an uploaded file.")
        try:
            return self.storage.get_file_path(cv.storage_key)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded CV file not found.") from exc

    async def upload_photo(self, user: User, cv_id: uuid.UUID, upload: UploadFile) -> CV:
        cv = self._owned_or_404(user, cv_id)
        if cv.source_type != CVSourceType.BUILDER:
            await upload.close()
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Only Builder CVs support a managed photo.")
        try:
            new_key = await self.storage.store_photo(user.id, upload)
        except CVFileValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        old_key = cv.photo_storage_key
        cv.photo_storage_key = new_key
        try:
            self.repository.commit()
        except Exception:
            self.storage.delete_file(new_key)
            raise
        self.storage.delete_file(old_key)
        return self.repository.refresh(cv)

    def delete_photo(self, user: User, cv_id: uuid.UUID) -> CV:
        cv = self._owned_or_404(user, cv_id)
        if cv.source_type != CVSourceType.BUILDER:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Only Builder CVs support a managed photo.")
        old_key = cv.photo_storage_key
        cv.photo_storage_key = None
        self.repository.commit()
        self.storage.delete_file(old_key)
        return self.repository.refresh(cv)

    def get_photo_path(self, cv: CV):
        if cv.source_type != CVSourceType.BUILDER or not cv.photo_storage_key:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV photo not found.")
        try:
            return self.storage.get_file_path(cv.photo_storage_key)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV photo not found.") from exc
