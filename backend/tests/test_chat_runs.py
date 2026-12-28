"""Synthetic durable/concurrent assistant regression coverage through the HTTP entry point."""
import asyncio
import time
import uuid
from types import SimpleNamespace
from backend.main import app
from backend.tests.client import TestClient


def wait_for(client, path, status):
    for _ in range(100):
        result = client.get(path + '/latest').json()
        if result['status'] == status:
            return result
        time.sleep(.02)
    raise AssertionError(result)


def test_jobs_survive_navigation_and_run_concurrently(monkeypatch):
    from backend import engagement_chat
    async def fake(eid, body, request):
        async def chunks():
            await asyncio.sleep(.2 if body.messages[-1].content == 'first' else .05)
            yield engagement_chat.content_event('reply ' + body.messages[-1].content)
            yield 'data: [DONE]\n\n'
        return SimpleNamespace(body_iterator=chunks())
    monkeypatch.setattr(engagement_chat, 'start_chat', fake)
    monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'true')
    monkeypatch.setenv('LLM_PROXY_URL', 'http://synthetic.invalid')
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic concurrent chat'}).json()['id']
        paths = []
        for question in ('first', 'second'):
            tid = client.post(f'/api/chat/engagement/{eid}/threads', json={}).json()['id']
            path = f'/api/assistant/engagements/{eid}/threads/{tid}/runs'
            payload = {'model': 'synthetic', 'messages': [{'role': 'user', 'content': question}], 'request_id': str(uuid.uuid4())}
            response = client.post(path, json=payload)
            assert response.status_code == 201, response.text
            assert client.post(path, json=payload).json()['id'] == response.json()['id']
            history = client.get(f'/api/chat/engagement/{eid}/threads/{tid}/messages').json()
            assert history[0]['content'] == question
            assert len(history) == 2
            paths.append(path)
        assert client.get(f'/api/engagements/{eid}').status_code == 200
        assert wait_for(client, paths[1], 'completed')['content'] == 'reply second'
        assert wait_for(client, paths[0], 'completed')['content'] == 'reply first'


def test_real_engine_background_stream_cancel_and_boundaries(monkeypatch):
    from contextlib import asynccontextmanager
    import httpx
    import json
    from fastapi.testclient import TestClient as AnonymousClient
    from backend.database import SessionLocal
    from backend.models import ChatRun, ChatMessage

    monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'true')
    monkeypatch.setenv('LLM_PROXY_URL', 'http://synthetic.invalid')
    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield ('data: '+json.dumps({'choices':[{'delta':{'content':'Synthetic partial'}}]})+'\n\n').encode()
            await asyncio.sleep(.1)
            yield ('data: '+json.dumps({'choices':[{'delta':{'content':' retained'}}]})+'\n\n').encode()
            await asyncio.sleep(2)
            yield b'data: {"choices":[{"delta":{"content":" complete"},"finish_reason":"stop"}]}\n\n'
            yield b'data: [DONE]\n\n'
    @asynccontextmanager
    async def provider(self, method, url, **kwargs):
        yield httpx.Response(200, request=httpx.Request(method, url), stream=Stream())
    monkeypatch.setattr(httpx.AsyncClient, 'stream', provider)
    with TestClient(app) as client, AnonymousClient(app) as member:
        eid = client.post('/api/engagements', json={'name':'Synthetic background boundaries'}).json()['id']
        other = client.post('/api/engagements', json={'name':'Synthetic other background'}).json()['id']
        tids = [client.post(f'/api/chat/engagement/{eid}/threads',json={}).json()['id'] for _ in range(2)]
        paths = [f'/api/assistant/engagements/{eid}/threads/{tid}/runs' for tid in tids]
        payload = {'model':'synthetic','messages':[{'role':'user','content':'Synthetic question'}],'request_id':str(uuid.uuid4())}
        runs = [client.post(path,json=payload).json() for path in paths]
        assert client.post(paths[0],json={**payload,'request_id':str(uuid.uuid4())}).status_code == 409
        assert client.delete(f'/api/chat/engagement/{eid}/threads/{tids[0]}').status_code == 409
        assert client.delete(f'/api/engagements/{eid}').status_code == 409
        assert client.get(f'/api/assistant/engagements/{other}/threads/{tids[0]}/runs/latest').status_code == 404
        assert client.post(paths[1]+'/'+runs[0]['id']+'/cancel').status_code == 404
        username = 'synthetic_'+uuid.uuid4().hex[:8]
        password = 'Synthetic-long-password-2026'
        uid = client.post('/api/auth/users',json={'username':username,'password':password}).json()['id']
        member.headers['X-CSRF-Token'] = member.post('/api/auth/login',json={'username':username,'password':password}).json()['csrf_token']
        assert member.get(paths[0]+'/latest').status_code == 404
        client.put(f'/api/auth/engagements/{eid}/members',json={'user_id':uid,'role':'viewer'})
        assert member.get(paths[0]+'/latest').status_code == 200
        assert member.post(paths[0],json=payload).status_code == 403
        assert member.post(paths[0]+'/'+runs[0]['id']+'/cancel').status_code == 403
        time.sleep(.15)
        stopped = client.post(paths[0]+'/'+runs[0]['id']+'/cancel').json()
        assert stopped['status'] == 'cancelled'
        assert stopped['content'] == 'Synthetic partial retained'
        assert wait_for(client,paths[1],'completed')['content'] == 'Synthetic partial retained complete'
        assert client.delete(f'/api/chat/engagement/{eid}/threads/{tids[0]}').status_code == 200
        with SessionLocal() as db:
            assert db.get(ChatRun,runs[0]['id']) is None
            assert db.query(ChatMessage).filter_by(thread_id=tids[0]).count() == 0
        assert client.delete(f'/api/engagements/{eid}').status_code == 204
        with SessionLocal() as db:
            assert db.query(ChatRun).filter_by(engagement_id=eid).count() == 0


def test_restart_marks_pending_run_interrupted_and_retains_messages():
    from backend import chat_runs
    from backend.database import SessionLocal
    from backend.models import ChatRun
    with TestClient(app) as client:
        eid = client.post('/api/engagements',json={'name':'Synthetic interrupted chat'}).json()['id']
        tid = client.post(f'/api/chat/engagement/{eid}/threads',json={}).json()['id']
        messages = client.post(f'/api/chat/engagement/{eid}/threads/{tid}/messages',json=[
            {'role':'user','content':'Synthetic saved question'}, {'role':'assistant','content':'Synthetic partial answer'}]).json()
        with SessionLocal() as db:
            db.add(ChatRun(id=str(uuid.uuid4()),thread_id=tid,engagement_id=eid,actor_id=1,request_id=str(uuid.uuid4()),model='synthetic',status='running',user_message_id=messages[0]['id'],assistant_message_id=messages[1]['id']))
            db.commit()
        chat_runs.recover_interrupted()
        result = client.get(f'/api/assistant/engagements/{eid}/threads/{tid}/runs/latest').json()
        assert result['status'] == 'interrupted'
        assert result['content'] == 'Synthetic partial answer'
        assert 'restarted' in result['error']
