import uuid

from fastapi.testclient import TestClient as AnonymousClient

from backend.database import SessionLocal
from backend.main import app
from backend.models import ChatMessage, ChatThread
from backend.tests.client import TestClient


def test_independent_conversations_legacy_and_deletion():
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic multi-chat'}).json()['id']
        root = f'/api/chat/engagement/{eid}'
        assert client.post(root, json=[{'role': 'user', 'content': 'Existing synthetic conversation'}]).status_code == 201
        legacy = client.get(root+'/threads').json()[0]
        assert legacy['is_legacy']
        assert client.get(root+f"/threads/{legacy['id']}/messages").json()[0]['content'] == 'Existing synthetic conversation'
        threads = [client.post(root+'/threads', json={}).json() for _ in range(2)]
        for index, thread in enumerate(threads):
            response = client.post(root+f"/threads/{thread['id']}/messages", json=[{'role': 'user', 'content': f'Synthetic topic {index}'}])
            assert response.status_code == 201, response.text
        assert len(client.get(root+'/threads').json()) == 3
        for index, thread in enumerate(threads):
            messages = client.get(root+f"/threads/{thread['id']}/messages").json()
            assert len(messages) == 1 and messages[0]['content'] == f'Synthetic topic {index}'
        named = {row['id']: row for row in client.get(root+'/threads').json()}
        assert named[threads[0]['id']]['title'] == 'Synthetic topic 0'
        assert client.patch(root+f"/threads/{threads[0]['id']}", json={'title': 'Revised synthetic title'}).json()['title'] == 'Revised synthetic title'
        assert client.get(root).json()[0]['content'] == 'Existing synthetic conversation'
        assert client.delete(root).json()['deleted'] == 1
        assert len(client.get(root+f"/threads/{threads[0]['id']}/messages").json()) == 1
        assert client.delete(root+f"/threads/{threads[0]['id']}").json()['deleted'] == 1
        assert client.get(root+f"/threads/{threads[0]['id']}/messages").status_code == 404
        assert len(client.get(root+f"/threads/{threads[1]['id']}/messages").json()) == 1
        assert client.delete(f'/api/engagements/{eid}').status_code == 204
        with SessionLocal() as db:
            assert db.query(ChatThread).filter_by(context_type='engagement', context_id=eid).count() == 0
            assert db.query(ChatMessage).filter_by(context_type='engagement', context_id=eid).count() == 0


def test_conversation_membership_and_context_boundaries():
    with TestClient(app) as admin, AnonymousClient(app) as member:
        allowed, other = [admin.post('/api/engagements', json={'name': name}).json()['id']
                          for name in ('Synthetic chat allowed', 'Synthetic chat other')]
        root = f'/api/chat/engagement/{allowed}'
        thread = admin.post(root+'/threads', json={'title': 'Synthetic boundary'}).json()['id']
        asset = admin.post(f'/api/engagements/{allowed}/assets', json={'name': 'Synthetic chat asset', 'asset_type':'host'}).json()['id']
        assert admin.get(f'/api/chat/engagement/{other}/threads/{thread}/messages').status_code == 404
        assert admin.get(f'/api/chat/asset/{asset}/threads/{thread}/messages').status_code == 404
        password = 'Synthetic-member-password-2026'
        username = 'synthetic_' + uuid.uuid4().hex[:8]
        uid = admin.post('/api/auth/users', json={'username':username,'password':password}).json()['id']
        member.headers['X-CSRF-Token'] = member.post('/api/auth/login', json={'username':username,'password':password}).json()['csrf_token']
        assert member.get(root+'/threads').status_code == 404
        admin.put(f'/api/auth/engagements/{allowed}/members', json={'user_id':uid,'role':'viewer'})
        assert member.get(root+'/threads').status_code == 200
        assert member.get(root+f'/threads/{thread}/messages').status_code == 200
        assert member.post(root+'/threads', json={}).status_code == 403
        assert member.post(root+f'/threads/{thread}/messages', json=[{'role':'user','content':'Denied'}]).status_code == 403
        assert member.delete(root+f'/threads/{thread}').status_code == 403
        admin.put(f'/api/auth/engagements/{allowed}/members', json={'user_id':uid,'role':'editor'})
        assert member.post(root+f'/threads/{thread}/messages', json=[{'role':'user','content':'Synthetic authorized'}]).status_code == 201
        assetroot = f'/api/chat/asset/{asset}'
        assetthread = admin.post(assetroot+'/threads', json={}).json()['id']
        assert admin.post(assetroot+f'/threads/{assetthread}/messages', json=[{'role':'user','content':'Synthetic asset message'}]).status_code == 201
        assert admin.delete(f'/api/assets/{asset}').status_code == 204
        with SessionLocal() as db:
            assert db.get(ChatThread, assetthread) is None
            assert db.query(ChatMessage).filter_by(thread_id=assetthread).count() == 0
