"""Create an isolated synthetic demonstration through the real FastAPI API.

Never imports the application until a new directory has been reserved. Re-running
against a completed demo returns its receipt without opening the database.
"""
import argparse
import io
import json
import os
from pathlib import Path

DEMO_VERSION = 1
RECEIPT = '.redledger-demo.json'
DEMO_NAME = 'Northstar · Application assurance (synthetic)'


def reserve_directory(directory: Path):
    try:
        directory.mkdir(mode=0o700, parents=False)
    except FileExistsError:
        receipt = directory / RECEIPT
        if directory.is_symlink() or receipt.is_symlink():
            raise ValueError('Demo destination cannot be a symlink')
        try:
            previous = json.loads(receipt.read_text())
        except (OSError, ValueError):
            raise ValueError('Refusing existing directory without a completed synthetic demo receipt')
        if previous.get('demo_version') != DEMO_VERSION or previous.get('status') != 'complete':
            raise ValueError('Demo destination is incomplete or has an unsupported receipt; use a new directory')
        return previous
    (directory / RECEIPT).write_text(json.dumps({'demo_version': DEMO_VERSION, 'status': 'creating'}))
    return None


def evidence_png():
    """Deterministic generated pixels, containing no source images or real records."""
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new('RGB', (1000, 560), '#10131a')
    draw = ImageDraw.Draw(image)
    title = ImageFont.load_default(size=30)
    text = ImageFont.load_default(size=21)
    small = ImageFont.load_default(size=16)
    draw.rounded_rectangle((32, 30, 968, 530), radius=20, fill='#181e29', outline='#334155', width=2)
    draw.text((65, 62), 'NORTHSTAR / SYNTHETIC EVIDENCE', fill='#e2e8f0', font=title)
    draw.text((65, 115), 'Access review - demonstration only', fill='#94a3b8', font=text)
    for y, label, value in [(190, 'Workspace', 'Customer portal'), (250, 'Role', 'Report reviewer'), (310, 'Export policy', 'Owner approval required')]:
        draw.text((65, y), label, fill='#94a3b8', font=text)
        draw.text((390, y), value, fill='#f8fafc', font=text)
    draw.rounded_rectangle((60, 375, 940, 440), radius=10, fill='#26364a')
    draw.text((80, 394), 'SYNTHETIC identifier: DEMO-REVIEW-0042', fill='#cbd5e1', font=text)
    draw.text((65, 482), 'Generated fixture. No real customer, account, or system was accessed.', fill='#94a3b8', font=small)
    output = io.BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


def seed_demo(client, password):
    def call(method, path, **kwargs):
        response = client.request(method, '/api' + path, **kwargs)
        if not response.is_success:
            # Do not echo submitted data or server response bodies into logs.
            raise RuntimeError(f'Demo API request failed: {method} {path} ({response.status_code})')
        return response.json() if response.content else None

    def login(username):
        response = call('POST', '/auth/login', json={'username': username, 'password': password})
        client.headers['X-CSRF-Token'] = response['csrf_token']

    login('demo-admin')
    engagement = call('POST', '/engagements', json={
        'name': DEMO_NAME, 'client_name': 'Northstar Example Company',
        'client_contact': 'assurance@example.invalid', 'start_date': '2027-01-04', 'end_date': '2027-01-15',
        'description': 'A synthetic application assurance engagement demonstrating clear ownership, evidence handling, and review-ready delivery.',
        'rules_of_engagement': 'Demonstration data only. No network scans, exploitation, or access to real systems are authorized by this fixture.',
        'in_scope': 'Customer portal and reporting API in an invented staging environment. Documentation-only targets under example.invalid and 192.0.2.0/24.',
        'out_scope': 'Production systems, third-party services, real people, payment data, and availability testing.',
    })
    eid = engagement['id']
    root = f'/engagements/{eid}'
    call('PATCH', root, json={'status': 'active'})
    for entry_type, value in [('domain', 'portal.example.invalid'), ('domain', 'api.example.invalid'), ('network', '192.0.2.0/24')]:
        call('POST', root + '/scope-entries', json={'entry_type': entry_type, 'value': value})
    assets = []
    for name, asset_type, target in [('Customer portal', 'web_page', 'https://portal.example.invalid'), ('Reporting API', 'api_endpoint', 'https://api.example.invalid'), ('Staging gateway', 'host', '192.0.2.10')]:
        assets.append(call('POST', root + '/assets', json={'name': name, 'asset_type': asset_type, 'target': target})['id'])
    specifications = [
        ('Export approval needs a named owner', 'High', 'reported', 'Platform team', '2027-01-12', 'NS-104', 'The synthetic export workflow has no assigned approval owner.', 'Sensitive exports may receive inconsistent review.', 'Assign an accountable owner and require documented review before delivery.'),
        ('Retention policy is not visible to reviewers', 'Medium', 'confirmed', 'Data governance', '2027-01-14', 'NS-108', 'The invented review screen does not show the retention schedule.', 'Reviewers may retain evidence beyond the agreed period.', 'Display the retention schedule and document the removal process.'),
        ('Review decisions need a durable history', 'Medium', 'remediated', 'Application team', '2027-01-10', 'NS-101', 'An earlier synthetic workflow replaced the most recent review decision.', 'Teams could not explain when a decision changed.', 'Retain append-only reviewer decisions associated with an immutable report revision.'),
        ('Evidence captions need consistent context', 'Low', 'remediated', 'Assurance team', '2027-01-09', 'NS-099', 'Some demonstration attachments lacked capture context.', 'A future reviewer may misunderstand what an attachment demonstrates.', 'Record a caption, capture time, linked finding, and integrity hash for each item.'),
        ('Document the next access review', 'Info', 'draft', 'Engagement lead', '2027-01-15', 'NS-112', 'The next synthetic access review has not yet been scheduled.', 'Ownership could become unclear between review cycles.', 'Record the next review date and responsible team in the handover.'),
    ]
    findings = []
    for index, (title, severity, status, owner, due, ticket, description, impact, remediation) in enumerate(specifications):
        finding = call('POST', root + '/findings', json={'title': title, 'severity': severity, 'description': description,
            'impact': impact, 'remediation': remediation, 'phase': 'reporting', 'status': 'draft', 'asset_ids': [assets[index % len(assets)]]})
        changes = {'status': status, 'remediation_owner': owner, 'due_date': due, 'ticket_reference': ticket}
        if status == 'remediated':
            changes.update(retest_date='2027-01-11', retest_result='passed', verification_notes='Synthetic retest confirms the documented control is present.')
        call('PATCH', f'/findings/{finding["id"]}', json=changes)
        findings.append(finding['id'])
    original = call('POST', f'/findings/{findings[0]}/screenshots', files={'file': ('synthetic-access-review.png', evidence_png(), 'image/png')}, data={'caption': 'Synthetic export approval screen before client redaction'})
    call('PATCH', f'/screenshots/{original["id"]}', json={'captured_at': '2027-01-06T10:30:00+00:00'})
    redacted = call('POST', f'/screenshots/{original["id"]}/redactions', json={'rectangles': [[60, 375, 880, 65]], 'note': 'Demonstration identifier removed from the client-facing copy.'})
    call('PATCH', f'/screenshots/{redacted["id"]}', json={'caption': 'Client-ready synthetic approval screen', 'finding_ids': [findings[0], findings[2]]})
    call('PATCH', f'/findings/{findings[2]}', json={'verification_evidence_ids': [redacted['id']]})
    call('POST', root + '/notes', json={'body': 'Internal synthetic handover: confirm the next review owner before sending the final report. This note is excluded from client reports.'})
    call('POST', f'/findings/{findings[0]}/notes', json={'body': 'Internal synthetic reviewer note: use the redacted evidence copy for delivery.'})
    call('POST', root + '/credentials', json={'username': 'demo-service-reference', 'secret': 'vault://synthetic/northstar/demo-only', 'secret_type': 'other', 'source': 'Synthetic vault reference; no usable credential', 'asset_ids': [assets[1]]})
    checklists = call('GET', root + '/checklists')
    for items in checklists.values():
        for item in items[:max(1, len(items) // 2)]:
            call('PATCH', f'/checklists/{item["id"]}', json={'is_checked': True})
    for action, target, notes in [
        ('Scope agreed', 'Synthetic staging environment', 'Targets are documentation-only addresses.'),
        ('Evidence reviewed', 'Export approval workflow', 'Original preserved; separate client copy redacted.'),
        ('Retest completed', 'Review history and evidence captions', 'Two synthetic findings verified as remediated.'),
        ('Report prepared', 'Executive delivery', 'Independent reviewer sign-off recorded.'),
    ]:
        call('POST', root + '/activity-log', json={'action': action, 'target': target, 'phase': 'reporting', 'notes': notes})
    branding = {'organization': 'Northstar Assurance · Synthetic', 'title': 'Application Assurance Review', 'footer': 'Synthetic demonstration — not a real assessment', 'accent': '#e11d48'}
    technical = call('POST', root + '/report', json={'template': 'technical', 'branding': branding, 'excluded_finding_ids': [findings[-1]]})['revision_id']
    executive = call('POST', root + '/report', json={'template': 'executive', 'branding': branding, 'excluded_finding_ids': [findings[-1]]})['revision_id']
    reviewer = call('POST', '/auth/users', json={'username': 'demo-reviewer', 'password': password})
    call('PUT', f'/auth/engagements/{eid}/members', json={'user_id': reviewer['id'], 'role': 'editor'})
    call('POST', '/auth/logout')
    login('demo-reviewer')
    call('POST', root + f'/report/revisions/{executive}/reviews', json={'decision': 'approved', 'comment': 'Synthetic independent review complete. Scope, exclusions, and redacted evidence checked.'})
    call('POST', '/auth/logout')
    return {'demo_version': DEMO_VERSION, 'status': 'complete', 'engagement_id': eid,
            'finding_ids': findings, 'evidence_ids': [original['id'], redacted['id']],
            'revision_ids': [technical, executive], 'accounts': ['demo-admin', 'demo-reviewer']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, required=True, help='New, dedicated synthetic data directory; never an existing application volume')
    parser.add_argument('--synthetic-only', action='store_true', required=True, help='Acknowledge this creates an isolated demonstration, never production data')
    args = parser.parse_args(argv)
    password = os.environ.get('REDLEDGER_DEMO_PASSWORD', '')
    if len(password) < 12:
        parser.error('Set REDLEDGER_DEMO_PASSWORD to a synthetic password of at least 12 characters')
    directory = args.data_dir.absolute()
    try:
        previous = reserve_directory(directory)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if previous:
        print(json.dumps({'message': 'Existing synthetic demo retained; no records changed', **previous}))
        return
    # These values are set before importing any database/application module.
    os.environ['DATA_DIR'] = str(directory)
    os.environ['SCAN_DIR'] = str(directory / 'scan')
    os.environ['REDLEDGER_ADMIN_USERNAME'] = 'demo-admin'
    os.environ['REDLEDGER_ADMIN_PASSWORD'] = password
    os.environ['REDLEDGER_AI_ENABLED'] = 'false'
    os.environ.pop('REDLEDGER_ENCRYPTION_KEY', None)
    os.environ.pop('REDLEDGER_SESSION_KEY', None)
    os.environ['REDLEDGER_PUBLIC_URL'] = 'http://127.0.0.1:8766'
    for key in ('REDLEDGER_OIDC_ISSUER', 'REDLEDGER_OIDC_CLIENT_ID', 'REDLEDGER_OIDC_CLIENT_SECRET', 'REDLEDGER_CORS_ORIGINS'):
        os.environ.pop(key, None)
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app) as client:
        receipt = seed_demo(client, password)
    (directory / RECEIPT).write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'message': 'Synthetic demo created', 'data_dir': str(directory), **receipt}))


if __name__ == '__main__':
    main()
