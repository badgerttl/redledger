from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import ChatMessage, ChatThread, ChatRun

router = APIRouter(tags=["chat"])
VALID_CONTEXT_TYPES = {"engagement", "asset"}
ROOT = "/chat/{context_type}/{context_id}"


class MessageIn(BaseModel):
    role: str
    content: str


class ThreadIn(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=160)


def validate_context(context_type):
    if context_type not in VALID_CONTEXT_TYPES:
        raise HTTPException(400, "Invalid chat context")


def serialize_messages(rows):
    return [{"id": row.id, "role": row.role, "content": row.content} for row in rows]


def serialize_thread(row):
    from sqlalchemy.orm import object_session
    from backend.chat_runs import serialize
    db = object_session(row)
    run = db.query(ChatRun).filter_by(thread_id=row.id).order_by(ChatRun.created_at.desc(), ChatRun.id.desc()).first()
    latest = serialize(db, run, content=False) if run else None
    return {"id": row.id, "title": row.title, "is_legacy": row.is_legacy,
            "created_at": row.created_at, "updated_at": row.updated_at, "latest_run": latest}


def find_thread(db, context_type, context_id, thread_id):
    validate_context(context_type)
    row = db.query(ChatThread).filter_by(id=thread_id, context_type=context_type, context_id=context_id).first()
    if row is None:
        raise HTTPException(404, "Conversation not found")
    return row


def legacy_thread(db, context_type, context_id, create=False):
    validate_context(context_type)
    row = db.query(ChatThread).filter_by(context_type=context_type, context_id=context_id, is_legacy=True).first()
    if row is None and create:
        row = ChatThread(id=str(uuid4()), context_type=context_type, context_id=context_id,
                         title="Previous conversation", is_legacy=True)
        db.add(row)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            row = db.query(ChatThread).filter_by(context_type=context_type, context_id=context_id, is_legacy=True).one()
    return row


def legacy_messages(db, context_type, context_id):
    thread = legacy_thread(db, context_type, context_id)
    predicates = [ChatMessage.thread_id.is_(None)]
    if thread:
        predicates.append(ChatMessage.thread_id == thread.id)
    return db.query(ChatMessage).filter(ChatMessage.context_type == context_type,
                                       ChatMessage.context_id == context_id, or_(*predicates))


def save_messages(db, thread, messages):
    created = []
    for message in messages:
        role = message.role if message.role in {"user", "assistant", "system"} else "user"
        row = ChatMessage(context_type=thread.context_type, context_id=thread.context_id,
                          thread_id=thread.id, role=role, content=message.content)
        db.add(row)
        created.append(row)
    if messages:
        if thread.title == "New chat":
            first = next((message.content for message in messages if message.role == "user" and message.content.strip()), None)
            if first:
                thread.title = " ".join(first.split())[:80]
        thread.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return serialize_messages(created)


@router.get(ROOT)
def get_chat(context_type: str, context_id: int, db: Session = Depends(get_db)):
    return serialize_messages(legacy_messages(db, context_type, context_id).order_by(ChatMessage.id).all())


@router.post(ROOT, status_code=201)
def append_chat(context_type: str, context_id: int, messages: list[MessageIn], db: Session = Depends(get_db)):
    validate_context(context_type)
    if not messages:
        return []
    thread = legacy_thread(db, context_type, context_id, create=True)
    from backend.chat_runs import ensure_no_active
    ensure_no_active(db, thread_id=thread.id)
    return save_messages(db, thread, messages)


@router.delete(ROOT)
def clear_chat(context_type: str, context_id: int, db: Session = Depends(get_db)):
    thread = legacy_thread(db, context_type, context_id)
    if thread:
        from backend.chat_runs import ensure_no_active
        ensure_no_active(db, thread_id=thread.id)
        db.query(ChatRun).filter_by(thread_id=thread.id).delete(synchronize_session=False)
    deleted = legacy_messages(db, context_type, context_id).delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted}


@router.get(ROOT + "/threads")
def list_threads(context_type: str, context_id: int, db: Session = Depends(get_db)):
    validate_context(context_type)
    rows = db.query(ChatThread).filter_by(context_type=context_type, context_id=context_id).order_by(
        ChatThread.updated_at.desc(), ChatThread.id).all()
    return [serialize_thread(row) for row in rows]


@router.post(ROOT + "/threads", status_code=201)
def create_thread(context_type: str, context_id: int, body: ThreadIn, db: Session = Depends(get_db)):
    validate_context(context_type)
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "Conversation title is required")
    row = ChatThread(id=str(uuid4()), context_type=context_type, context_id=context_id, title=title)
    db.add(row)
    db.commit()
    return serialize_thread(row)


@router.patch(ROOT + "/threads/{thread_id}")
def rename_thread(context_type: str, context_id: int, thread_id: str, body: ThreadIn, db: Session = Depends(get_db)):
    row = find_thread(db, context_type, context_id, thread_id)
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "Conversation title is required")
    row.title = title
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return serialize_thread(row)


@router.delete(ROOT + "/threads/{thread_id}")
def delete_thread(context_type: str, context_id: int, thread_id: str, db: Session = Depends(get_db)):
    row = find_thread(db, context_type, context_id, thread_id)
    from backend.chat_runs import ensure_no_active
    ensure_no_active(db, thread_id=row.id)
    db.query(ChatRun).filter_by(thread_id=row.id).delete(synchronize_session=False)
    deleted = db.query(ChatMessage).filter_by(thread_id=row.id).delete(synchronize_session=False)
    db.delete(row)
    db.commit()
    return {"deleted": deleted}


@router.get(ROOT + "/threads/{thread_id}/messages")
def get_thread_messages(context_type: str, context_id: int, thread_id: str, db: Session = Depends(get_db)):
    row = find_thread(db, context_type, context_id, thread_id)
    return serialize_messages(db.query(ChatMessage).filter_by(thread_id=row.id).order_by(ChatMessage.id).all())


@router.post(ROOT + "/threads/{thread_id}/messages", status_code=201)
def append_thread_messages(context_type: str, context_id: int, thread_id: str, messages: list[MessageIn], db: Session = Depends(get_db)):
    row = find_thread(db, context_type, context_id, thread_id)
    from backend.chat_runs import ensure_no_active
    ensure_no_active(db, thread_id=row.id)
    return save_messages(db, row, messages)
