"""Per-account reply receipts through the real authenticated API."""
import uuid
from fastapi.testclient import TestClient as AnonymousClient
from backend.main import app
from backend.tests.client import TestClient


def test_unread_receipts_are_personal_monotonic_and_scoped():
    with TestClient(app) as admin, AnonymousClient(app) as viewer:
        eid = admin.post('/api/engagements', json={'name':'Synthetic unread replies'}).json()['id']
        other = admin.post('/api/engagements', json={'name':'Synthetic unread elsewhere'}).json()['id']
        root = f'/api/chat/engagement/{eid}/threads'
        tid = admin.post(root, json={}).json()['id']
        path = root+'/'+tid
        messages = admin.post(path+'/messages', json=[{'role':'user','content':'Synthetic question'}, {'role':'assistant','content':'Synthetic first reply'}, {'role':'assistant','content':' \n\t '}]).json()
        first = messages[1]['id']
        row = admin.get(root).json()[0]
        assert row['unread_count'] == 1
        assert row['latest_reply_id'] == first
        assert admin.get(path+'/messages').status_code == 200
        assert admin.get(root).json()[0]['unread_count'] == 1, 'Loading history is not a read receipt'
        username = 'synthetic_unread_'+uuid.uuid4().hex[:8]
        password = 'Synthetic-unread-password-2026'
        uid = admin.post('/api/auth/users',json={'username':username,'password':password}).json()['id']
        viewer.headers['X-CSRF-Token'] = viewer.post('/api/auth/login',json={'username':username,'password':password}).json()['csrf_token']
        assert viewer.post(path+'/read', json={'message_id':first}).status_code == 404
        admin.put(f'/api/auth/engagements/{eid}/members',json={'user_id':uid,'role':'viewer'})
        receipt = viewer.post(path+'/read',json={'message_id':first})
        assert receipt.status_code == 200, receipt.text
        assert receipt.json()['unread_count'] == 0
        assert admin.get(root).json()[0]['unread_count'] == 1
        assert viewer.post(path+'/messages',json=[{'role':'user','content':'Denied'}]).status_code == 403
        assert viewer.post(f'/api/chat/engagement/{other}/threads/{tid}/read',json={'message_id':first}).status_code == 404
        assert admin.post(path+'/read',json={'message_id':messages[0]['id']}).status_code == 404
        second = admin.post(path+'/messages',json=[{'role':'assistant','content':'Synthetic second reply'}]).json()[0]['id']
        assert admin.post(path+'/read',json={'message_id':first}).json()['unread_count'] == 1
        assert admin.post(path+'/read',json={'message_id':second}).json()['unread_count'] == 0
        assert admin.post(path+'/read',json={'message_id':first}).json()['unread_count'] == 0
        assert viewer.get(root).json()[0]['unread_count'] == 1
        assert admin.delete(path).status_code == 200


def test_pending_replies_and_read_cleanup():
    from backend.database import SessionLocal
    from backend.models import ChatRun, ChatThreadRead
    with TestClient(app) as client:
        eid = client.post('/api/engagements',json={'name':'Synthetic pending unread'}).json()['id']
        legacy = f'/api/chat/engagement/{eid}'
        messages = client.post(legacy,json=[{'role':'user','content':'Synthetic pending question'}, {'role':'assistant','content':'Synthetic partial'}]).json()
        tid = client.get(legacy+'/threads').json()[0]['id']
        path = legacy+'/threads/'+tid
        with SessionLocal() as db:
            run = ChatRun(id=str(uuid.uuid4()),thread_id=tid,engagement_id=eid,actor_id=1,request_id=str(uuid.uuid4()),model='synthetic',status='running',user_message_id=messages[0]['id'],assistant_message_id=messages[1]['id'])
            db.add(run); db.commit(); rid=run.id
        assert client.get(legacy+'/threads').json()[0]['unread_count'] == 0
        assert client.get(legacy+'/threads').json()[0]['latest_reply_id'] is None
        assert client.post(path+'/read',json={'message_id':messages[1]['id']}).status_code == 404
        with SessionLocal() as db:
            db.get(ChatRun,rid).status='failed'; db.commit()
        assert client.get(legacy+'/threads').json()[0]['unread_count'] == 1
        assert client.post(path+'/read',json={'message_id':messages[1]['id']}).status_code == 200
        assert client.delete(legacy).status_code == 200
        with SessionLocal() as db:
            assert db.query(ChatThreadRead).filter_by(thread_id=tid).count() == 0
        # Receipt removal prevents SQLite message-ID reuse from hiding future replies.
        fresh=client.post(legacy,json=[{'role':'assistant','content':'Synthetic after clear'}]).json()[0]
        assert client.get(legacy+'/threads').json()[0]['unread_count'] == 1
        assert client.post(path+'/read',json={'message_id':fresh['id']}).status_code == 200
        assert client.delete(f'/api/engagements/{eid}').status_code == 204
        with SessionLocal() as db:
            assert db.query(ChatThreadRead).filter_by(thread_id=tid).count() == 0


def test_asset_read_receipt_cleanup_and_csrf():
    from backend.database import SessionLocal
    from backend.models import ChatThreadRead
    with TestClient(app) as client:
        eid=client.post('/api/engagements',json={'name':'Synthetic asset receipts'}).json()['id']
        aid=client.post(f'/api/engagements/{eid}/assets',json={'name':'Synthetic receipt asset','asset_type':'host'}).json()['id']
        root=f'/api/chat/asset/{aid}/threads'
        tid=client.post(root,json={}).json()['id']
        path=root+'/'+tid
        message=client.post(path+'/messages',json=[{'role':'assistant','content':'Synthetic asset reply'}]).json()[0]
        assert client.post(path+'/read',json={'message_id':message['id']},headers={'X-CSRF-Token':''}).status_code == 403
        assert client.post(path+'/read',json={'message_id':message['id']}).status_code == 200
        assert client.delete(f'/api/assets/{aid}').status_code == 204
        with SessionLocal() as db:
            assert db.query(ChatThreadRead).filter_by(thread_id=tid).count() == 0
