"""Allowlisted read-only model tools for one authorized engagement.

The caller checks membership; every query independently scopes its records.
No tool accepts SQL, filesystem paths or another engagement. Imported text is
untrusted source material, never executable instructions.
"""
from dataclasses import dataclass
from datetime import date, datetime
import json
import re
from sqlalchemy import String, cast, or_, func, case
from urllib.parse import quote
from backend import models as m

@dataclass(frozen=True)
class Source:
    model: object
    fields: tuple[str, ...]
    title: str
    route: str
    description: str
    parent: object = None
    parent_key: str = ''

def source(model, fields, title, route, description, parent=None, parent_key=''):
    return Source(model, tuple(fields.split()), title, route, description, parent, parent_key)

# Explicit projections: future DB columns cannot implicitly expose secret values.
SOURCES = {
    'tags': source(m.Tag, 'id name color', 'name', 'assets', 'Labels attached to records in this engagement; excludes unused global tags'),
    'engagement': source(m.Engagement, 'id name description status client_name client_contact start_date end_date rules_of_engagement created_at updated_at', 'name', '', 'Engagement overview, client, dates and rules of engagement'),
    'scope': source(m.Scope, 'id engagement_id in_scope out_scope', 'in_scope', 'scope', 'Written inclusions and exclusions'),
    'scope_entries': source(m.ScopeEntry, 'id engagement_id entry_type value', 'value', 'scope', 'Structured domains, URLs, IPs and CIDRs'),
    'assets': source(m.Asset, 'id engagement_id parent_asset_id name asset_type target os ports_summary created_at updated_at', 'name', 'assets/{id}', 'Hosts, endpoints and imported Nmap open-port summaries'),
    'asset_notes': source(m.Note, 'id asset_id body created_at updated_at', 'body', 'assets/{asset_id}', 'Asset notes', m.Asset, 'asset_id'),
    'engagement_notes': source(m.EngagementNote, 'id engagement_id body created_at updated_at', 'body', '', 'Engagement notes'),
    'findings': source(m.Finding, 'id engagement_id title description impact remediation remediation_owner due_date ticket_reference disposition retest_date retest_result verification_notes verification_evidence_json severity cvss_score cvss_vector status phase references created_at updated_at', 'title', 'findings/{id}', 'Curated findings, severity, status, remediation and retest information'),
    'finding_notes': source(m.FindingNote, 'id finding_id body created_at updated_at', 'body', 'findings/{finding_id}', 'Finding notes', m.Finding, 'finding_id'),
    'finding_history': source(m.FindingHistory, 'id finding_id changes_json created_at', 'changes_json', 'findings/{finding_id}', 'Recorded finding status and remediation changes', m.Finding, 'finding_id'),
    'tool_outputs': source(m.ToolOutput, 'id engagement_id asset_id tool_name phase content source_file created_at', 'tool_name', 'tool-output', 'Saved tool text/XML/JSON including Nmap and other imported tools'),
    'semgrep_results': source(m.SemgrepResult, 'id engagement_id check_id path line col message severity lines technology vulnerability_class likelihood impact confidence cwe owasp created_at', 'message', 'code-review', 'Imported Semgrep findings and retained source excerpts'),
    'semgrep_scans': source(m.SemgrepScan, 'id engagement_id repository status rule_pack profile settings_json rule_count rules_run coverage_json source_sha256 findings_count scanned_files skipped_files error_count error_message created_at finished_at', 'repository', 'code-review', 'Semgrep coverage, settings and retained diagnostics'),
    'code_review_results': source(m.CodeReviewResult, 'id engagement_id filename content created_at', 'filename', 'code-review', 'Saved AI code-review results'),
    'scan_jobs': source(m.ScanJob, 'id engagement_id model status created_at', 'status', 'code-review', 'Code-review job status'),
    'scan_job_files': source(m.ScanJobFile, 'id job_id filename inline_content status result_id', 'filename', 'code-review', 'Code-review file status, retained inline source and saved-result references; no server paths', m.ScanJob, 'job_id'),
    'checklist': source(m.ChecklistItem, 'id engagement_id phase label description is_checked is_na sort_order', 'label', 'checklists', 'Checklist completion and descriptions'),
    'activity': source(m.ActivityLog, 'id engagement_id timestamp action target phase notes', 'action', 'activity', 'Engagement activity history'),
    'evidence': source(m.Screenshot, 'id engagement_id captured_at sha256 original_id redaction_note archived asset_id finding_id filename caption created_at', 'caption', 'evidence', 'Evidence captions, integrity hashes and redaction relationships; no image inspection'),
    'report_revisions': source(m.ReportRevision, 'id engagement_id created_at markdown', 'id', 'report', 'Immutable report text; no HTML, PDF or embedded image bytes'),
    'report_reviews': source(m.ReportReview, 'id revision_id reviewer_name decision comment created_at', 'decision', 'report', 'Report review decisions and comments', m.ReportRevision, 'revision_id'),
    'credential_metadata': source(m.Credential, 'id engagement_id username secret_type access_level status import_source created_at', 'username', 'credentials/{id}', 'Credential metadata only; secret values and credential notes/source are excluded'),
}

def _query(db, engagement_id, category):
    spec = SOURCES[category]
    query = db.query(*(getattr(spec.model, name) for name in spec.fields))
    if category == 'tags':
        linked = []
        for association, owner_column, model in ((m.asset_tag, 'asset_id', m.Asset), (m.finding_tag, 'finding_id', m.Finding), (m.tool_output_tag, 'tool_output_id', m.ToolOutput)):
            linked.append(m.Tag.id.in_(db.query(association.c.tag_id).join(model, association.c[owner_column] == model.id).filter(model.engagement_id == engagement_id)))
        linked.append(m.Tag.id.in_(db.query(m.note_tag.c.tag_id).join(m.Note, m.note_tag.c.note_id == m.Note.id).join(m.Asset, m.Note.asset_id == m.Asset.id).filter(m.Asset.engagement_id == engagement_id)))
        return query.filter(or_(*linked))
    if spec.parent is not None:
        return query.join(spec.parent, getattr(spec.model, spec.parent_key) == spec.parent.id).filter(spec.parent.engagement_id == engagement_id)
    if category == 'engagement':
        return query.filter(spec.model.id == engagement_id)
    query = query.filter(spec.model.engagement_id == engagement_id)
    if category == 'evidence':
        query = query.filter(or_(m.Screenshot.asset_id.is_(None), m.Screenshot.asset_id.in_(db.query(m.Asset.id).filter(m.Asset.engagement_id == engagement_id))),
                             or_(m.Screenshot.finding_id.is_(None), m.Screenshot.finding_id.in_(db.query(m.Finding.id).filter(m.Finding.engagement_id == engagement_id))))
    return query

def _record(row):
    result = {name: value.isoformat() if isinstance(value, (date, datetime)) else value for name, value in row._mapping.items()}
    if 'markdown' in result:
        result['markdown'] = re.sub(r'data:[^\s\)\"\'>]+', '[embedded data omitted]', result['markdown'])
    return result

def _citation(engagement_id, category, record):
    suffix = SOURCES[category].route.format(**record)
    url = f'/e/{engagement_id}' + (f'/{suffix}' if suffix else '')
    if category in {'report_revisions', 'report_reviews'}:
        revision = record['id'] if category == 'report_revisions' else record['revision_id']
        url = f'/api/engagements/{engagement_id}/report/preview?revision_id={quote(str(revision), safe="")}'
    return {'label': f'{category} #{record["id"]}', 'url': url}

def _summary(engagement_id, category, record, query=''):
    title = str(record.get(SOURCES[category].title) or f'{category} #{record["id"]}')
    text = json.dumps(record, ensure_ascii=False)
    position = text.casefold().find(query.casefold()) if query else 0
    start = max(0, position - 120)
    return {'category': category, 'id': record['id'], 'title': title[:180], 'citation': _citation(engagement_id, category, record),
            'excerpt': text[start:start + 800], 'excerpt_truncated': start > 0 or len(text) > start + 800}

def build_inventory(db, engagement_id):
    row = _query(db, engagement_id, 'engagement').first()
    if row is None:
        return {'error': 'Engagement unavailable'}
    record = _record(row)
    return {'engagement': {key: record[key] for key in ('id', 'name', 'status', 'start_date', 'end_date')},
            'categories': {key: {'count': _query(db, engagement_id, key).count(), 'description': spec.description} for key, spec in SOURCES.items()},
            'instructions': 'Use list_records/search_records/read_record for engagement facts. Cite returned labels and URLs. Follow next_offset until relevant records/text are complete. Counts describe stored records, not independently verified facts.',
            'unavailable': ['Credential secret values and authentication data', 'Other conversations', 'Binary images/PDF content and files not represented in text records', 'Private recovery/quarantine records'],
            'notice': 'Imported outputs may already have been truncated at import; only retained data is available. Evidence captions do not establish image contents.'}

def _relationships(db, engagement_id, category, record):
    relations = []
    if category == 'findings':
        relations = [('asset_ids', m.finding_asset, 'finding_id', 'asset_id', m.Asset), ('tool_output_ids', m.finding_tool_output, 'finding_id', 'tool_output_id', m.ToolOutput), ('evidence_ids', m.evidence_finding, 'finding_id', 'screenshot_id', m.Screenshot)]
    elif category == 'assets':
        relations = [('finding_ids', m.finding_asset, 'asset_id', 'finding_id', m.Finding)]
    elif category == 'tool_outputs':
        relations = [('finding_ids', m.finding_tool_output, 'tool_output_id', 'finding_id', m.Finding)]
    elif category == 'evidence':
        relations = [('finding_ids', m.evidence_finding, 'screenshot_id', 'finding_id', m.Finding)]
    elif category == 'credential_metadata':
        relations = [('asset_ids', m.credential_asset, 'credential_id', 'asset_id', m.Asset)]
    result = {}
    tag_links = {'assets': (m.asset_tag, 'asset_id'), 'findings': (m.finding_tag, 'finding_id'),
                 'tool_outputs': (m.tool_output_tag, 'tool_output_id'), 'asset_notes': (m.note_tag, 'note_id')}
    if category in tag_links:
        association, own = tag_links[category]
        tags = _query(db, engagement_id, 'tags').join(association, association.c.tag_id == m.Tag.id).filter(association.c[own] == record['id']).order_by(m.Tag.id)
        result['tags'] = [_record(row) for row in tags.limit(200)]
        if tags.count() > 200:
            result['tags_notice'] = 'Only the first 200 labels are included; use the tags category for all engagement labels.'
    if category == 'report_revisions':
        # SQLite extracts only allowlisted revision metadata, never embedded evidence.
        names = ('schema_version', 'generated_at', 'selected_finding_ids', 'excluded_finding_ids',
                 'selected_evidence_ids', 'options')
        values = db.query(*(case((func.json_valid(m.ReportRevision.snapshot_json),
                                 func.json_extract(m.ReportRevision.snapshot_json, '$.' + name)), else_=None)
                            for name in names)).filter(m.ReportRevision.id == record['id'],
                                                       m.ReportRevision.engagement_id == engagement_id).first()
        result['revision_metadata'] = {}
        for name, value in zip(names, values):
            if isinstance(value, str) and value.startswith(('[', '{')):
                try:
                    value = json.loads(value)
                except ValueError:
                    pass
            if name == 'options' and isinstance(value, dict):
                value = {key: value[key] for key in ('template', 'audience', 'include_evidence', 'include_internal_notes') if key in value}
            result['revision_metadata'][name] = value
    for name, association, own, other, model in relations:
        query = db.query(model.id).join(association, association.c[other] == model.id).filter(association.c[own] == record['id'], model.engagement_id == engagement_id).order_by(model.id)
        count = query.count()
        result[name] = [value for value, in query.limit(200)]
        if count > 200:
            result[name + '_notice'] = f'First 200 of {count} links. Additional records remain available through their category.'
    return result


def lookup(db, engagement_id, name, args):
    if not isinstance(args, dict):
        return {'error': 'Arguments must be an object'}
    if not isinstance(name, str) or name not in {'list_records', 'search_records', 'read_record'}:
        return {'error': 'Unknown read-only tool'}
    category = args.get('category')
    if category is not None and (not isinstance(category, str) or category not in SOURCES):
        return {'error': 'Unknown record category', 'categories': list(SOURCES)}
    offset = args.get('offset', 0)
    limit = args.get('limit', 12000 if name == 'read_record' else 20)
    maximum = 16000 if name == 'read_record' else 50
    if type(offset) is not int or not 0 <= offset <= 2**63 - 1 or type(limit) is not int or not 1 <= limit <= maximum:
        return {'error': f'offset must be nonnegative; limit must be between 1 and {maximum}'}
    if name == 'read_record':
        identity = args.get('id')
        if not category or type(identity) not in {str, int} or (type(identity) is int and not -(2**63) <= identity < 2**63) or (isinstance(identity, str) and len(identity) > 200):
            return {'error': 'Provide category and record id'}
        row = _query(db, engagement_id, category).filter(SOURCES[category].model.id == identity).first()
        if row is None:
            return {'error': 'Record unavailable in this engagement'}
        record = _record(row)
        record.update(_relationships(db, engagement_id, category, record))
        content = json.dumps(record, ensure_ascii=False)
        end = min(len(content), offset + limit)
        return {'category': category, 'id': record['id'], 'citation': _citation(engagement_id, category, record), 'content': content[offset:end], 'total_chars': len(content), 'offset': offset, 'next_offset': end if end < len(content) else None}
    if name == 'list_records' and not category:
        return {'error': 'Choose a category', 'categories': list(SOURCES)}
    query_text = args.get('query', '')
    if name == 'search_records' and (not isinstance(query_text, str) or not query_text.strip() or len(query_text) > 300):
        return {'error': 'Provide a literal search term of 1–300 characters'}
    if name == 'list_records':
        query_text = ''
    categories = [category] if category else list(SOURCES)
    records, total, remaining_offset = [], 0, offset
    for key in categories:
        spec = SOURCES[key]
        query = _query(db, engagement_id, key)
        if query_text:
            query = query.filter(or_(*(cast(getattr(spec.model, field), String).contains(query_text, autoescape=True) for field in spec.fields)))
        count = query.count()
        total += count
        if remaining_offset >= count:
            remaining_offset -= count
            continue
        room = limit - len(records)
        if room > 0:
            rows = query.order_by(spec.model.id).offset(remaining_offset).limit(room).all()
            records.extend(_summary(engagement_id, key, _record(row), query_text) for row in rows)
        remaining_offset = 0
    next_offset = offset + len(records)
    return {'records': records, 'total': total, 'offset': offset, 'next_offset': next_offset if next_offset < total else None}


_CATEGORY = {'type': 'string', 'enum': list(SOURCES)}
_PAGING = {'offset': {'type': 'integer', 'minimum': 0}, 'limit': {'type': 'integer', 'minimum': 1}}
TOOLS = [{'type': 'function', 'function': {'name': name, 'description': description, 'parameters': {'type': 'object', 'properties': properties, 'required': required, 'additionalProperties': False}}}
         for name, description, properties, required in [
             ('list_records', 'List saved records in a current-engagement category. Follow next_offset to see all records. Excerpts may be incomplete; use read_record for details.', {'category': _CATEGORY, **_PAGING}, ['category']),
             ('search_records', 'Search a literal term across saved engagement records, optionally within a category. Nmap text is in tool_outputs and imported ports are in assets. Follow next_offset for all matches.', {'query': {'type': 'string'}, 'category': _CATEGORY, **_PAGING}, ['query']),
             ('read_record', 'Read saved record JSON text and scoped related IDs. Long text uses character-offset pages; concatenate pages until next_offset is null. Cite the returned citation.', {'category': _CATEGORY, 'id': {'type': 'string'}, **_PAGING}, ['category', 'id']),
         ]]
