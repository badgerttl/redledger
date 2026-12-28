-- Original RedLedger schema before phased hardening (synthetic fixture; no user data).
-- Source: backend/models.py at 673c5f2ff7b425be1942078e827cdc7cb31e7609.

CREATE TABLE chat_messages (
	id INTEGER NOT NULL, 
	context_type VARCHAR(20) NOT NULL, 
	context_id INTEGER NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	content TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_chat_messages_id ON chat_messages (id);

CREATE INDEX ix_chat_messages_context_id ON chat_messages (context_id);

CREATE TABLE engagements (
	id INTEGER NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	description TEXT, 
	status VARCHAR(20), 
	client_name VARCHAR(255), 
	client_contact TEXT, 
	start_date VARCHAR(10), 
	end_date VARCHAR(10), 
	rules_of_engagement TEXT, 
	authorization_doc VARCHAR(500), 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_engagements_id ON engagements (id);

CREATE TABLE settings (
	"key" VARCHAR(100) NOT NULL, 
	value TEXT, 
	PRIMARY KEY ("key")
);

CREATE TABLE tags (
	id INTEGER NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	color VARCHAR(7), 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE INDEX ix_tags_id ON tags (id);

CREATE TABLE activity_logs (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	timestamp DATETIME, 
	action TEXT NOT NULL, 
	target VARCHAR(255), 
	phase VARCHAR(50), 
	notes TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_activity_logs_id ON activity_logs (id);

CREATE TABLE assets (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	parent_asset_id INTEGER, 
	name VARCHAR(255) NOT NULL, 
	asset_type VARCHAR(20) NOT NULL, 
	target VARCHAR(500), 
	os VARCHAR(100), 
	ports_summary TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE, 
	FOREIGN KEY(parent_asset_id) REFERENCES assets (id) ON DELETE SET NULL
);

CREATE INDEX ix_assets_id ON assets (id);

CREATE TABLE checklist_items (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	phase VARCHAR(50) NOT NULL, 
	label VARCHAR(255) NOT NULL, 
	description TEXT, 
	is_checked BOOLEAN, 
	is_na BOOLEAN, 
	sort_order INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_checklist_items_id ON checklist_items (id);

CREATE TABLE code_review_results (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	filename VARCHAR(500) NOT NULL, 
	content TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_code_review_results_id ON code_review_results (id);

CREATE TABLE credentials (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	username VARCHAR(255), 
	secret VARCHAR(500), 
	secret_type VARCHAR(20), 
	source TEXT, 
	access_level VARCHAR(100), 
	notes TEXT, 
	status VARCHAR(20), 
	import_source VARCHAR(100), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_credentials_id ON credentials (id);

CREATE TABLE engagement_notes (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	body TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_engagement_notes_id ON engagement_notes (id);

CREATE TABLE findings (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	description TEXT, 
	impact TEXT, 
	remediation TEXT, 
	severity VARCHAR(20), 
	cvss_score FLOAT, 
	cvss_vector VARCHAR(255), 
	status VARCHAR(20), 
	phase VARCHAR(50), 
	"references" TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_findings_id ON findings (id);

CREATE TABLE scan_jobs (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	model VARCHAR(200) NOT NULL, 
	system_prompt TEXT, 
	status VARCHAR(20), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_scan_jobs_id ON scan_jobs (id);

CREATE TABLE scope_entries (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	entry_type VARCHAR(20) NOT NULL, 
	value VARCHAR(500) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_scope_entries_id ON scope_entries (id);

CREATE TABLE scopes (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	in_scope TEXT, 
	out_scope TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (engagement_id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_scopes_id ON scopes (id);

CREATE TABLE semgrep_results (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	check_id VARCHAR(500), 
	path VARCHAR(500), 
	line INTEGER, 
	col INTEGER, 
	message TEXT, 
	severity VARCHAR(20), 
	lines TEXT, 
	technology VARCHAR(500), 
	vulnerability_class VARCHAR(255), 
	likelihood VARCHAR(50), 
	impact VARCHAR(50), 
	confidence VARCHAR(50), 
	cwe TEXT, 
	owasp TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE
);

CREATE INDEX ix_semgrep_results_id ON semgrep_results (id);

CREATE TABLE asset_tag (
	asset_id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	PRIMARY KEY (asset_id, tag_id), 
	FOREIGN KEY(asset_id) REFERENCES assets (id) ON DELETE CASCADE, 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE
);

CREATE TABLE credential_asset (
	credential_id INTEGER NOT NULL, 
	asset_id INTEGER NOT NULL, 
	PRIMARY KEY (credential_id, asset_id), 
	FOREIGN KEY(credential_id) REFERENCES credentials (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES assets (id) ON DELETE CASCADE
);

CREATE TABLE finding_asset (
	finding_id INTEGER NOT NULL, 
	asset_id INTEGER NOT NULL, 
	PRIMARY KEY (finding_id, asset_id), 
	FOREIGN KEY(finding_id) REFERENCES findings (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES assets (id) ON DELETE CASCADE
);

CREATE TABLE finding_notes (
	id INTEGER NOT NULL, 
	finding_id INTEGER NOT NULL, 
	body TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(finding_id) REFERENCES findings (id) ON DELETE CASCADE
);

CREATE INDEX ix_finding_notes_id ON finding_notes (id);

CREATE TABLE finding_tag (
	finding_id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	PRIMARY KEY (finding_id, tag_id), 
	FOREIGN KEY(finding_id) REFERENCES findings (id) ON DELETE CASCADE, 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE
);

CREATE TABLE notes (
	id INTEGER NOT NULL, 
	asset_id INTEGER NOT NULL, 
	body TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(asset_id) REFERENCES assets (id) ON DELETE CASCADE
);

CREATE INDEX ix_notes_id ON notes (id);

CREATE TABLE scan_job_files (
	id INTEGER NOT NULL, 
	job_id INTEGER NOT NULL, 
	filename VARCHAR(500) NOT NULL, 
	file_path VARCHAR(1000), 
	inline_content TEXT, 
	status VARCHAR(20), 
	result_id INTEGER, 
	error_message TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(job_id) REFERENCES scan_jobs (id) ON DELETE CASCADE
);

CREATE INDEX ix_scan_job_files_id ON scan_job_files (id);

CREATE TABLE screenshots (
	id INTEGER NOT NULL, 
	asset_id INTEGER, 
	finding_id INTEGER, 
	file_path VARCHAR(500) NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	caption TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(asset_id) REFERENCES assets (id) ON DELETE CASCADE, 
	FOREIGN KEY(finding_id) REFERENCES findings (id) ON DELETE CASCADE
);

CREATE INDEX ix_screenshots_id ON screenshots (id);

CREATE TABLE tool_outputs (
	id INTEGER NOT NULL, 
	engagement_id INTEGER NOT NULL, 
	asset_id INTEGER, 
	tool_name VARCHAR(100), 
	phase VARCHAR(50), 
	content TEXT, 
	source_file VARCHAR(500), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(engagement_id) REFERENCES engagements (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES assets (id) ON DELETE SET NULL
);

CREATE INDEX ix_tool_outputs_id ON tool_outputs (id);

CREATE TABLE finding_tool_output (
	finding_id INTEGER NOT NULL, 
	tool_output_id INTEGER NOT NULL, 
	PRIMARY KEY (finding_id, tool_output_id), 
	FOREIGN KEY(finding_id) REFERENCES findings (id) ON DELETE CASCADE, 
	FOREIGN KEY(tool_output_id) REFERENCES tool_outputs (id) ON DELETE CASCADE
);

CREATE TABLE note_tag (
	note_id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	PRIMARY KEY (note_id, tag_id), 
	FOREIGN KEY(note_id) REFERENCES notes (id) ON DELETE CASCADE, 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE
);

CREATE TABLE tool_output_tag (
	tool_output_id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	PRIMARY KEY (tool_output_id, tag_id), 
	FOREIGN KEY(tool_output_id) REFERENCES tool_outputs (id) ON DELETE CASCADE, 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE
);
