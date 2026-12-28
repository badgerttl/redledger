import json
from uuid import uuid4

from backend.database import SessionLocal
from backend.main import app
from backend.models import Asset, ReportRevision, Screenshot, Tag, asset_tag
from backend.engagement_context import build_inventory, lookup
from backend.tests.client import TestClient


def test_context_scopes_tags_evidence_and_report_metadata():
    with TestClient(app) as client:
        own, other = [client.post('/api/engagements', json={'name': name}).json()['id']
                      for name in ('Synthetic context records', 'Synthetic excluded records')]
        with SessionLocal() as db:
            ours = Asset(engagement_id=own, name='Synthetic owned asset', asset_type='host')
            theirs = Asset(engagement_id=other, name='SYNTHETIC_FOREIGN_ASSET', asset_type='host')
            linked = Tag(name='synthetic-linked-' + uuid4().hex[:8], color='#000000')
            foreign = Tag(name='SYNTHETIC_FOREIGN_TAG_' + uuid4().hex[:8], color='#ffffff')
            db.add_all([ours, theirs, linked, foreign]); db.flush()
            db.execute(asset_tag.insert(), [{'asset_id': ours.id, 'tag_id': linked.id}, {'asset_id': theirs.id, 'tag_id': foreign.id}])
            inconsistent = Screenshot(engagement_id=own, asset_id=theirs.id, filename='synthetic.png', file_path='PRIVATE_SERVER_PATH', caption='SYNTHETIC_INCONSISTENT_EVIDENCE')
            revision = ReportRevision(id=str(uuid4()), engagement_id=own, snapshot_json=json.dumps({
                'selected_finding_ids': [1001], 'excluded_finding_ids': [1002],
                'selected_evidence_ids': [1003], 'options': {'audience': 'client', 'template': 'technical', 'SYNTHETIC_UNEXPECTED_SECRET': 'private'},
                'findings': [{'screenshots': [{'data_uri': 'data:image/png;base64,SYNTHETIC_IMAGE_BYTES'}]}]}),
                markdown='Synthetic report ![image](data:image/png;base64,SYNTHETIC_IMAGE_BYTES)', html='<p>synthetic</p>', pdf=b'SYNTHETIC_PDF')
            malformed = ReportRevision(id=str(uuid4()), engagement_id=own, snapshot_json='not-json', markdown='Synthetic legacy report', html='', pdf=b'')
            db.add_all([inconsistent, revision, malformed]); db.commit()
            try:
                inventory = build_inventory(db, own)
                assert inventory['categories']['tags']['count'] == 1
                assert inventory['categories']['evidence']['count'] == 0
                results = lookup(db, own, 'search_records', {'query': 'SYNTHETIC_FOREIGN'})
                assert results['total'] == 0
                asset = json.loads(lookup(db, own, 'read_record', {'category': 'assets', 'id': ours.id})['content'])
                assert asset['tags'] == [{'id': linked.id, 'name': linked.name, 'color': '#000000'}]
                report = lookup(db, own, 'read_record', {'category': 'report_revisions', 'id': revision.id})
                assert report['citation']['url'].endswith('revision_id=' + revision.id)
                text = report['content']
                assert 'SYNTHETIC_IMAGE_BYTES' not in text and 'SYNTHETIC_UNEXPECTED_SECRET' not in text
                metadata = json.loads(text)['revision_metadata']
                assert metadata['selected_finding_ids'] == [1001] and metadata['excluded_finding_ids'] == [1002]
                legacy = json.loads(lookup(db, own, 'read_record', {'category': 'report_revisions', 'id': malformed.id})['content'])
                assert legacy['revision_metadata']['selected_finding_ids'] is None
                assert lookup(db, own, 'read_record', {'category': 'evidence', 'id': inconsistent.id}).get('error')
                assert lookup(db, own, 'list_records', {'category': 'assets', 'offset': 2**90}).get('error')
            finally:
                # These deliberately invalid records must not poison later recovery tests.
                db.rollback()
                for row in (inconsistent, revision, malformed):
                    db.delete(row)
                db.commit()
