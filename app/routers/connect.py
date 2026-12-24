import json
import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.dependencies import require_role
from app.core.security import decode_access_token
from app.models.connect import ConnectConversationStatus
from app.models.user import User, UserRole
from app.repositories.connect_repository import ConnectRepository
from app.repositories.user_repository import UserRepository
from app.schemas.connect import (
    ConnectConversationItem,
    ConnectConversationListResponse,
    ConnectInboxFilter,
    ConnectMarkReadResponse,
    ConnectMessageCreateRequest,
    ConnectMessageListResponse,
    ConnectMessageResponse,
    ConnectOutreachRequest,
    ConnectOutreachStatusResponse,
    ConnectRespondRequest,
    ConnectUnreadCountResponse,
)
from app.services.connect_attachment_storage import (
    CONNECT_ATTACHMENT_MAX_BYTES,
    INLINE_SAFE_MIME_TYPES,
)
from app.services.connect_service import (
    ConnectService,
    send_connect_invite_email_background,
)
from app.services.connect_ws_manager import connect_ws_manager


router = APIRouter(prefix="/connect", tags=["GJob Connect"])


def _require_connect_participant(
    current_user: User = Depends(require_role(UserRole.CANDIDATE, UserRole.RECRUITER)),
) -> User:
    return current_user


def _authenticate_ws_token(token: str | None) -> User | None:
    if not token:
        return None
    payload = decode_access_token(token)
    if payload is None:
        return None
    sub = payload.get("sub")
    if not sub:
        return None
    try:
        user_id = uuid.UUID(str(sub))
    except ValueError:
        return None
    with SessionLocal() as db:
        user = UserRepository(db).get_by_id(user_id)
        if user is None or not user.is_active:
            return None
        if user.role not in (UserRole.CANDIDATE, UserRole.RECRUITER):
            return None
        token_auth_version = payload.get("auth_version")
        if not isinstance(token_auth_version, int) or token_auth_version != user.auth_version:
            return None
        db.expunge(user)
        return user


@router.get(
    "/unread-count",
    response_model=ConnectUnreadCountResponse,
    summary="Get unread message count and pending invite count for GJob Connect",
)
def get_connect_unread_count(
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    return ConnectService(db).get_unread_summary(current_user)


@router.get(
    "/conversations",
    response_model=ConnectConversationListResponse,
    summary="List GJob Connect conversations for the current user",
)
def list_connect_conversations(
    filter: ConnectInboxFilter = Query(default=ConnectInboxFilter.all),
    search: Optional[str] = Query(default=None, max_length=160),
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    return ConnectService(db).list_conversations(
        current_user, inbox_filter=filter, search=search
    )


@router.get(
    "/outreach-status/{candidate_id}",
    response_model=ConnectOutreachStatusResponse,
    summary="Check whether the recruiter already sent a Connect invite to a candidate (Paid plans only)",
)
def get_outreach_status(
    candidate_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return ConnectService(db).get_outreach_status(current_user, candidate_id)


@router.post(
    "/outreach",
    response_model=ConnectConversationItem,
    status_code=status.HTTP_201_CREATED,
    summary="Send a Connect invitation to a public-CV candidate (Paid plans only)",
)
async def create_connect_outreach(
    payload: ConnectOutreachRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    result = ConnectService(db).create_outreach(current_user, payload)
    background_tasks.add_task(
        send_connect_invite_email_background,
        to_email=result.candidate_email,
        candidate_name=result.candidate_name,
        company_name=result.company_name,
        recruiter_name=result.recruiter_name,
        conversation_id=result.conversation.id,
        initial_preview=result.conversation.last_message_preview or payload.initial_message[:200],
    )
    await connect_ws_manager.broadcast_to_users(
        [result.conversation.recruiter_id, result.conversation.candidate_id],
        {
            "event": "connect.invite_created",
            "conversation_id": str(result.conversation.id),
            "status": result.conversation.status.value,
            "message": result.message.model_dump(mode="json"),
        },
    )
    return result.conversation


@router.post(
    "/from-application/{application_id}",
    response_model=ConnectConversationItem,
    summary="Open or retrieve an ACCEPTED GJob Connect conversation for a job application",
)
async def open_connect_from_application(
    application_id: uuid.UUID,
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    item = ConnectService(db).open_from_application(current_user, application_id)
    await connect_ws_manager.broadcast_to_users(
        [item.recruiter_id, item.candidate_id],
        {
            "event": "connect.conversation_opened",
            "conversation_id": str(item.id),
            "status": item.status.value,
        },
    )
    return item


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ConnectMessageListResponse,
    summary="List messages in a GJob Connect conversation",
)
def list_connect_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    return ConnectService(db).list_messages(current_user, conversation_id, limit=limit)


@router.post(
    "/conversations/{conversation_id}/respond",
    response_model=ConnectConversationItem,
    summary="Accept or decline a pending GJob Connect invitation (Candidate only)",
)
async def respond_to_connect_invite(
    conversation_id: uuid.UUID,
    payload: ConnectRespondRequest,
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    item = ConnectService(db).respond_to_invite(
        current_user, conversation_id, payload.action
    )
    await connect_ws_manager.broadcast_to_users(
        [item.recruiter_id, item.candidate_id],
        {
            "event": "connect.invite_responded",
            "conversation_id": str(item.id),
            "status": item.status.value,
        },
    )
    return item


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ConnectMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a message in an accepted GJob Connect conversation",
)
async def send_connect_message(
    conversation_id: uuid.UUID,
    payload: ConnectMessageCreateRequest,
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    conv_item, msg_res, recipient_id = ConnectService(db).send_message(
        current_user, conversation_id, payload.content
    )
    await connect_ws_manager.broadcast_to_users(
        [current_user.id, recipient_id],
        {
            "event": "connect.message_created",
            "conversation_id": str(conv_item.id),
            "message": msg_res.model_dump(mode="json"),
        },
    )
    return msg_res


@router.post(
    "/conversations/{conversation_id}/attachments",
    response_model=ConnectMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and send an image or document attachment in an accepted GJob Connect conversation",
)
async def send_connect_attachment(
    conversation_id: uuid.UUID,
    file: UploadFile = File(...),
    content: str = Form(default=""),
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    payload = await file.read(CONNECT_ATTACHMENT_MAX_BYTES + 1)
    conv_item, msg_res, recipient_id = ConnectService(db).send_attachment_message(
        current_user,
        conversation_id,
        raw_filename=file.filename,
        payload=payload,
        content=content,
    )
    await connect_ws_manager.broadcast_to_users(
        [current_user.id, recipient_id],
        {
            "event": "connect.message_created",
            "conversation_id": str(conv_item.id),
            "message": msg_res.model_dump(mode="json"),
        },
    )
    return msg_res


@router.get(
    "/conversations/{conversation_id}/messages/{message_id}/attachment",
    summary="View or download an attachment from a GJob Connect conversation",
)
def get_connect_attachment(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    download: bool = Query(default=False),
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    msg, file_path = ConnectService(db).get_attachment_file(
        current_user, conversation_id, message_id
    )
    mime = msg.attachment_mime_type or "application/octet-stream"
    disposition = (
        "attachment"
        if download or mime not in INLINE_SAFE_MIME_TYPES
        else "inline"
    )
    file_headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }
    if mime != "application/pdf":
        file_headers["Content-Security-Policy"] = (
            "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
        )
    return FileResponse(
        file_path,
        media_type=mime,
        filename=msg.attachment_filename or file_path.name,
        content_disposition_type=disposition,
        headers=file_headers,
    )


@router.post(
    "/conversations/{conversation_id}/read",
    response_model=ConnectMarkReadResponse,
    summary="Mark all incoming messages in a conversation as read",
)
async def mark_connect_conversation_read(
    conversation_id: uuid.UUID,
    current_user: User = Depends(_require_connect_participant),
    db: Session = Depends(get_db),
):
    res, other_user_id = ConnectService(db).mark_read(current_user, conversation_id)
    if res.marked_count > 0:
        await connect_ws_manager.broadcast_to_users(
            [current_user.id, other_user_id],
            {
                "event": "connect.messages_read",
                "conversation_id": str(res.conversation_id),
                "reader_id": str(current_user.id),
                "read_at": res.read_at.isoformat() if res.read_at else None,
            },
        )
    return res


def _resolve_typing_peer(user_id: uuid.UUID, conversation_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as db:
        conv = ConnectRepository(db).get_conversation_by_id(conversation_id)
        if conv is None or conv.status != ConnectConversationStatus.ACCEPTED:
            return None
        if user_id == conv.recruiter_id:
            return conv.candidate_id
        if user_id == conv.candidate_id:
            return conv.recruiter_id
        return None


@router.websocket("/ws")
async def connect_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
):
    user = _authenticate_ws_token(token)
    if user is None:
        await websocket.close(code=4401)
        return

    verified_peers: dict[uuid.UUID, uuid.UUID] = {}
    await connect_ws_manager.connect(user.id, websocket)
    try:
        await websocket.send_json({"event": "connect.ready", "user_id": str(user.id)})
        while True:
            text = await websocket.receive_text()
            stripped = text.strip()
            if stripped.lower() == "ping":
                await websocket.send_json({"event": "pong"})
                continue
            if not stripped.startswith("{"):
                continue
            try:
                frame = json.loads(stripped)
            except (ValueError, TypeError):
                continue
            if not isinstance(frame, dict) or frame.get("event") != "connect.typing":
                continue
            raw_conv_id = frame.get("conversation_id")
            if not isinstance(raw_conv_id, str):
                continue
            try:
                conv_id = uuid.UUID(raw_conv_id)
            except ValueError:
                continue

            peer_id = verified_peers.get(conv_id)
            if peer_id is None:
                peer_id = _resolve_typing_peer(user.id, conv_id)
                if peer_id is None:
                    continue
                if len(verified_peers) > 100:
                    verified_peers.clear()
                verified_peers[conv_id] = peer_id

            await connect_ws_manager.send_to_user(
                peer_id,
                {
                    "event": "connect.typing",
                    "conversation_id": str(conv_id),
                    "sender_id": str(user.id),
                    "is_typing": bool(frame.get("is_typing")),
                },
            )
    except WebSocketDisconnect:
        pass
    finally:
        await connect_ws_manager.disconnect(user.id, websocket)
