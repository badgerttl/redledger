"""Durable chat runs. The single-container worker outlives individual HTTP requests."""
import asyncio
from datetime import datetime, timezone
import json
import time
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from backend.database import SessionLocal
from backend.models import ChatMessage, ChatRun, ChatThread

ACTIVE = ('queued', 'running')
_tasks = {}


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def serialize(db, run, content=True):
    result = {key: getattr(run, key) for key in ('id', 'request_id', 'status', 'error', 'user_message_id', 'assistant_message_id')}
    result['lookup'] = json.loads(run.lookup_json or 'null')
    if content:
        message = db.get(ChatMessage, run.assistant_message_id)
        result['content'] = message.content if message else ''
    return result


def ensure_no_active(db, **scope):
    if db.query(ChatRun).filter_by(**scope).filter(ChatRun.status.in_(ACTIVE)).first():
        raise HTTPException(409, 'Stop the active reply before changing this conversation or deleting its engagement.')


def scoped(db, engagement_id, thread_id):
    from backend.routers.chat_history import find_thread
    return find_thread(db, 'engagement', engagement_id, thread_id)


def recover_interrupted():
    with SessionLocal() as db:
        db.query(ChatRun).filter(ChatRun.status.in_(ACTIVE)).update({
            'status': 'interrupted', 'error': 'The server restarted before this reply finished. Your question and any received answer are saved.',
            'updated_at': now()}, synchronize_session=False)
        db.commit()


async def shutdown():
    tasks = list(_tasks.values())
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    recover_interrupted()


def persist(run_id, content, lookup, status='running', error=''):
    from backend.engagement_chat import check_access
    with SessionLocal() as db:
        row = db.get(ChatRun, run_id)
        if not row or row.status not in ACTIVE:
            return False
        # Access may be revoked during the provider call, including after the last lookup.
        if status in ('running', 'completed'):
            check_access(db, row.actor_id, row.engagement_id)
        message = db.get(ChatMessage, row.assistant_message_id)
        thread = db.get(ChatThread, row.thread_id)
        if not message or not thread:
            return False
        message.content = content
        row.lookup_json = json.dumps(lookup)
        row.status, row.error, row.updated_at = status, error, now()
        thread.updated_at = now()
        db.commit()
        return True


async def execute(run_id, eid, actor_id, body):
    from backend.engagement_chat import start_chat
    content, lookup, error = '', None, ''
    last_write = 0
    class WorkerRequest:
        state = SimpleNamespace(user_id=actor_id)
        async def is_disconnected(self):
            return False
    try:
        if not persist(run_id, content, lookup):
            return
        response = await start_chat(eid, body, WorkerRequest())
        async for event in response.body_iterator:
            if isinstance(event, bytes):
                event = event.decode()
            for line in event.splitlines():
                if not line.startswith('data:') or line[5:].strip() == '[DONE]':
                    continue
                value = json.loads(line[5:])
                for choice in value.get('choices', []):
                    content += choice.get('delta', {}).get('content') or ''
                if value.get('context_lookup'):
                    lookup = value['context_lookup']
                if value.get('error'):
                    error = value['error'].get('message', 'The provider could not finish this reply.')
            if time.monotonic() - last_write >= .3:
                if not persist(run_id, content, lookup):
                    return
                last_write = time.monotonic()
        persist(run_id, content, None, 'failed' if error else 'completed', error)
    except asyncio.CancelledError:
        persist(run_id, content, None, 'interrupted', 'The server stopped before this reply finished. Your question and any received answer are saved.')
        raise
    except HTTPException as exc:
        persist(run_id, content, None, 'failed', str(exc.detail))
    except Exception:
        # Neither provider bodies nor user content belong in operational logs/errors.
        persist(run_id, content, None, 'failed', 'The reply could not finish. Your question and any received answer are saved; retry when the provider is available.')
    finally:
        _tasks.pop(run_id, None)


async def create(engagement_id, thread_id, body, actor_id):
    from backend.routers.assistant import _llm_base_url, EngagementChatRequest, ChatMessage as InputMessage
    from backend.engagement_chat import check_access
    if not _llm_base_url():
        raise HTTPException(503, 'AI is disabled or unconfigured. Configure the provider in server settings.')
    if not body.messages or body.messages[-1].role != 'user' or not body.messages[-1].content.strip():
        raise HTTPException(422, 'A user question is required.')
    if any(item.role not in ('user', 'assistant', 'system') for item in body.messages):
        raise HTTPException(422, 'Invalid message role.')
    systems = [item for item in body.messages if item.role == 'system']
    if sum(len(item.content) for item in systems) + len(body.messages[-1].content) > 120000:
        raise HTTPException(413, 'The question or instructions are too large. Shorten them and retry.')
    request_id = str(body.request_id)
    with SessionLocal() as db:
        check_access(db, actor_id, engagement_id)
        thread = scoped(db, engagement_id, thread_id)
        existing = db.query(ChatRun).filter_by(thread_id=thread_id, request_id=request_id).first()
        if existing:
            return serialize(db, existing), False
        ensure_no_active(db, thread_id=thread_id)
        # Keep the browser's configured model context pruning; durable history remains untouched.
        history = [item for item in body.messages[:-1] if item.role != 'system']
        question = body.messages[-1]
        user = ChatMessage(thread_id=thread_id, context_type='engagement', context_id=engagement_id, role='user', content=question.content)
        answer = ChatMessage(thread_id=thread_id, context_type='engagement', context_id=engagement_id, role='assistant', content='')
        db.add_all([user, answer]); db.flush()
        run = ChatRun(id=str(uuid4()), thread_id=thread_id, engagement_id=engagement_id, actor_id=actor_id,
                      request_id=request_id, model=body.model, user_message_id=user.id, assistant_message_id=answer.id)
        db.add(run)
        if thread.title == 'New chat':
            thread.title = ' '.join(question.content.split())[:80]
        thread.updated_at = now()
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.query(ChatRun).filter_by(thread_id=thread_id, request_id=request_id).first()
            if existing:
                return serialize(db, existing), False
            raise HTTPException(409, 'This conversation already has an active reply.')
        result = serialize(db, run)
        generated = EngagementChatRequest(model=body.model, messages=[*systems, *history, question], thread_id=thread_id)
        _tasks[run.id] = asyncio.create_task(execute(run.id, engagement_id, actor_id, generated))
        return result, True


def latest(engagement_id, thread_id):
    with SessionLocal() as db:
        scoped(db, engagement_id, thread_id)
        row = db.query(ChatRun).filter_by(thread_id=thread_id).order_by(ChatRun.created_at.desc(), ChatRun.id.desc()).first()
        return serialize(db, row) if row else None


async def cancel(engagement_id, thread_id, run_id):
    with SessionLocal() as db:
        scoped(db, engagement_id, thread_id)
        row = db.query(ChatRun).filter_by(id=run_id, thread_id=thread_id, engagement_id=engagement_id).first()
        if not row:
            raise HTTPException(404, 'Reply not found in this conversation')
        active = row.status in ACTIVE
    task = _tasks.get(run_id)
    if active and task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    with SessionLocal() as db:
        row = db.get(ChatRun, run_id)
        if not row:
            raise HTTPException(404, 'Reply not found in this conversation')
        if active and row.status in (*ACTIVE, 'interrupted'):
            row.status, row.error, row.updated_at = 'cancelled', '', now()
            db.commit()
        return serialize(db, row)
