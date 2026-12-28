import os
import uuid
import httpx
from fastapi.testclient import TestClient as AnonymousClient
from backend.tests.client import TestClient
from backend.main import app
from backend.database import SessionLocal, engine
from sqlalchemy import text


def test_authentication_csrf_and_revocation():
    with AnonymousClient(app) as client:
        assert client.get('/api/engagements').status_code == 401
        response = client.post('/api/auth/login', json={'username': 'admin', 'password': os.environ['REDLEDGER_ADMIN_PASSWORD']})
        assert response.status_code == 200
        assert 'HttpOnly' in response.headers['set-cookie']
        assert client.post('/api/engagements', json={'name': 'Synthetic denied'}).status_code == 403
        csrf = response.json()['csrf_token']
        client.headers['X-CSRF-Token'] = csrf
        assert client.post('/api/engagements', json={'name': 'Synthetic denied'}, headers={'Origin': 'https://synthetic-untrusted.invalid'}).status_code == 403
        cookie = client.cookies.get('rl_session')
        assert client.post('/api/auth/logout').status_code == 200
        client.cookies.set('rl_session', cookie)
        assert client.get('/api/engagements').status_code == 401


def test_engagement_boundaries_and_encrypted_secrets():
    with TestClient(app) as admin, AnonymousClient(app) as member:
        username = 'synthetic_' + uuid.uuid4().hex[:8]
        password = 'Synthetic-member-password-2026'
        user = admin.post('/api/auth/users', json={'username': username, 'password': password}).json()
        allowed = admin.post('/api/engagements', json={'name': 'Synthetic allowed'}).json()['id']
        denied = admin.post('/api/engagements', json={'name': 'Synthetic denied'}).json()['id']
        asset = admin.post(f'/api/engagements/{denied}/assets', json={'name': 'Synthetic asset', 'asset_type': 'host'}).json()['id']
        finding = admin.post(f'/api/engagements/{denied}/findings', json={'title': 'Synthetic private finding'}).json()['id']
        note = admin.post(f'/api/findings/{finding}/notes', json={'body': 'Synthetic private note'}).json()['id']
        assert admin.post(f'/api/engagements/{allowed}/findings', json={'title': 'Synthetic mixed ownership', 'asset_ids': [asset]}).status_code == 422
        assert admin.put(f'/api/auth/engagements/{allowed}/members', json={'user_id': user['id'], 'role': 'viewer'}).status_code == 200
        login = member.post('/api/auth/login', json={'username': username, 'password': password})
        member.headers['X-CSRF-Token'] = login.json()['csrf_token']
        assert [e['id'] for e in member.get('/api/engagements').json()] == [allowed]
        for path in (f'/engagements/{denied}', f'/findings/{finding}', f'/assets/{asset}', f'/chat/engagement/{denied}', f'/chat/asset/{asset}', f'/engagements/{denied}/report/download'):
            assert member.get('/api' + path).status_code == 404, path
        assert member.patch(f'/api/finding-notes/{note}', json={'body': 'Synthetic edit'}).status_code == 404
        assert member.post(f'/api/engagements/{allowed}/findings', json={'title': 'Synthetic read-only'}).status_code == 403
        admin.put(f'/api/auth/engagements/{allowed}/members', json={'user_id': user['id'], 'role': 'editor'})
        response = member.post(f'/api/engagements/{allowed}/credentials', json={'username': 'synthetic', 'secret': 'SYNTHETIC_SECRET_VALUE'})
        assert response.status_code == 201
        credential = response.json()['id']
        assert 'SYNTHETIC_SECRET_VALUE' not in response.text
        assert 'SYNTHETIC_SECRET_VALUE' not in member.get(f'/api/credentials/{credential}').text
        with engine.connect() as connection:
            value = connection.execute(text('SELECT secret FROM credentials WHERE id=:id'), {'id': credential}).scalar_one()
            assert value.startswith('fernet:v1:') and 'SYNTHETIC_SECRET_VALUE' not in value
        assert member.post(f'/api/credentials/{credential}/reveal').json()['secret'] == 'SYNTHETIC_SECRET_VALUE'
        assert member.get(f'/api/engagements/{allowed}/export').status_code == 403
        assert member.get('/api/code-scanner/scan-directories').status_code == 403
        assert member.post('/api/auth/users', json={'username': 'synthetic-escalation', 'password': password, 'is_admin': True}).status_code == 403
        assert admin.delete(f'/api/auth/engagements/{allowed}/members/{user["id"]}').status_code == 204
        assert member.get(f'/api/credentials/{credential}').status_code == 404
        assert admin.patch(f'/api/auth/users/{user["id"]}', json={'active': False}).status_code == 200
        assert member.get('/api/engagements').status_code == 401
        audit = admin.get('/api/auth/audit').text
        assert 'SYNTHETIC_SECRET_VALUE' not in audit
        assert '/credentials/{credential_id}/reveal' in audit


def test_oidc_with_synthetic_provider_and_nonce_validation(monkeypatch):
    from backend.routers import auth
    from authlib.integrations.starlette_client import OAuth
    from joserfc.jwk import RSAKey
    from joserfc import jwt
    from urllib.parse import parse_qs, urlsplit
    import time
    issuer = 'https://synthetic-idp.invalid'
    key = RSAKey.generate_key(2048, parameters={'kid': 'synthetic-key'})
    nonce = {'value': '', 'wrong': False}
    def provider(request):
        if request.url.path == '/.well-known/openid-configuration':
            return httpx.Response(200, json={'issuer': issuer, 'authorization_endpoint': issuer + '/authorize',
                'token_endpoint': issuer + '/token', 'jwks_uri': issuer + '/keys',
                'id_token_signing_alg_values_supported': ['RS256']})
        if request.url.path == '/keys':
            return httpx.Response(200, json={'keys': [key.as_dict()]})
        if request.url.path == '/token':
            claims = {'iss': issuer, 'sub': 'synthetic-subject', 'aud': 'synthetic-client', 'iat': int(time.time()),
                      'exp': int(time.time()) + 120, 'nonce': 'wrong' if nonce['wrong'] else nonce['value']}
            token = jwt.encode({'alg': 'RS256', 'kid': 'synthetic-key'}, claims, key)
            return httpx.Response(200, json={'access_token': 'synthetic-access', 'token_type': 'Bearer', 'id_token': token})
        raise AssertionError('Unexpected synthetic provider request')
    registry = OAuth()
    remote = registry.register('synthetic', client_id='synthetic-client', client_secret='synthetic-client-secret',
        server_metadata_url=issuer + '/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid', 'code_challenge_method': 'S256', 'transport': httpx.MockTransport(provider)})
    monkeypatch.setattr(auth, 'oidc_client', lambda: (remote, issuer))
    with AnonymousClient(app) as client:
        for wrong in (False, True):
            response = client.get('/api/auth/oidc/login', follow_redirects=False)
            assert response.status_code == 302
            params = parse_qs(urlsplit(response.headers['location']).query)
            assert params['code_challenge_method'] == ['S256']
            nonce.update(value=params['nonce'][0], wrong=wrong)
            response = client.get('/api/auth/oidc/callback', params={'code': 'synthetic-code', 'state': params['state'][0]}, follow_redirects=False)
            assert response.status_code == (401 if wrong else 303), response.text
            if not wrong:
                session = client.get('/api/auth/session')
                assert session.status_code == 200
                assert session.json()['user']['is_admin'] is False
                assert client.get('/api/engagements').json() == []


def test_validation_and_sanitized_sharing_do_not_disclose_secrets():
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'SYNTHETIC_PRIVATE_CLIENT'}).json()['id']
        client.post(f'/api/engagements/{eid}/findings', json={'title': 'SYNTHETIC_PRIVATE_TITLE', 'description': 'SYNTHETIC_SECRET', 'severity': 'SYNTHETIC_SECRET'})
        response = client.get(f'/api/engagements/{eid}/share-summary')
        assert response.status_code == 200
        assert 'SYNTHETIC_' not in response.text
        assert response.json()['severity_counts']['Other'] == 1
        response = client.post('/api/auth/login', json={'username': 'admin', 'password': 'SYNTHETIC_SECRET' * 100})
        assert response.status_code == 422
        assert 'SYNTHETIC_SECRET' not in response.text


def test_additive_upgrade_preserves_existing_secret_and_is_idempotent():
    from backend.models import Engagement
    from backend.migrations import migrate
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic upgrade'}).json()['id']
        with engine.begin() as connection:
            result = connection.execute(text("INSERT INTO credentials(engagement_id, username, secret) VALUES (:eid, 'synthetic', 'SYNTHETIC_LEGACY_SECRET')"), {'eid': eid})
            cid = result.lastrowid
        migrate(engine)
        migrate(engine)
        response = client.post(f'/api/credentials/{cid}/reveal')
        assert response.status_code == 200
        assert response.json()['secret'] == 'SYNTHETIC_LEGACY_SECRET'
        with engine.connect() as connection:
            from backend.migrations import CURRENT_VERSION
            assert connection.execute(text('SELECT max(version) FROM schema_migrations')).scalar_one() == CURRENT_VERSION
            assert connection.execute(text('SELECT secret FROM credentials WHERE id=:id'), {'id': cid}).scalar_one() != 'SYNTHETIC_LEGACY_SECRET'


def test_engagement_deletion_removes_new_owned_records():
    from backend.models import ReportRevision, EngagementMember
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic deletion'}).json()['id']
        assert client.post(f'/api/engagements/{eid}/report', json={}).status_code == 200
        assert client.delete(f'/api/engagements/{eid}').status_code == 204
        with SessionLocal() as db:
            assert db.query(ReportRevision).filter_by(engagement_id=eid).count() == 0
            assert db.query(EngagementMember).filter_by(engagement_id=eid).count() == 0


def test_wrong_encryption_key_fails_without_rewriting_data(monkeypatch):
    from backend.security import migrate_credentials
    from cryptography.fernet import Fernet, InvalidToken
    import pytest
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic key retention'}).json()['id']
        cid = client.post(f'/api/engagements/{eid}/credentials', json={'secret': 'SYNTHETIC_RETAINED'}).json()['id']
        with engine.connect() as connection:
            before = connection.execute(text('SELECT secret FROM credentials WHERE id=:id'), {'id': cid}).scalar_one()
        monkeypatch.setenv('REDLEDGER_ENCRYPTION_KEY', Fernet.generate_key().decode())
        with pytest.raises(InvalidToken):
            migrate_credentials(engine)
        with engine.connect() as connection:
            assert connection.execute(text('SELECT secret FROM credentials WHERE id=:id'), {'id': cid}).scalar_one() == before
