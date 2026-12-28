#!/usr/bin/env python3
"""Verify vendored community rule bytes offline, without scanning source."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def smoke(root):
    """Compile all local rules; inspect invented source without executing it."""
    source = '''const express = require('express');
const mysql = require('mysql');
const axios = require('axios');
const child = require('child_process');
const fs = require('fs');
function syntheticHandler(req, res) {
  mysql.query("SELECT * FROM demo WHERE id=" + req.query.id);
  axios.get(req.query.url);
  fs.readFile(req.query.path, function() {});
  child.exec(req.query.command);
  res.send(req.query.html);
}
'''
    with tempfile.TemporaryDirectory(prefix="redledger-community-smoke-") as temporary:
        target = Path(temporary)
        (target / "example.js").write_text(source)
        (target / "example.ts").write_text(source.replace("req, res", "req: any, res: any"))
        (target / ".semgrepignore").write_text("")
        env = {"PATH": os.defpath, "HOME": temporary, "TMPDIR": temporary,
               "LANG": "C.UTF-8", "SEMGREP_SEND_METRICS": "off",
               "SEMGREP_ENABLE_VERSION_CHECK": "0",
               "SEMGREP_SETTINGS_FILE": str(target / "settings.yml"),
               "SEMGREP_LOG_FILE": str(target / "semgrep.log")}
        binary = os.environ.get("REDLEDGER_SEMGREP_BINARY", "/opt/semgrep/bin/semgrep")
        result = subprocess.run([binary, "scan", "--config", str(root / "rules"),
                                 "--json", "--no-rewrite-rule-ids", "--no-git-ignore",
                                 "--metrics=off", "--disable-version-check", "--jobs", "2",
                                 "--timeout", "5", "."], cwd=temporary, env=env,
                                capture_output=True, text=True, timeout=90)
        if result.returncode:
            raise SystemExit("Synthetic community rule compilation failed: " + result.stderr)
        payload = json.loads(result.stdout)
        if payload.get("errors"):
            raise SystemExit("Synthetic community rule scan returned errors")
        expected = {"node_sqli_injection", "node_ssrf", "generic_path_traversal",
                    "generic_os_command_exec", "express_xss"}
        for name in ("example.js", "example.ts"):
            found = {row["check_id"] for row in payload["results"] if row["path"] == name}
            if not expected <= found:
                raise SystemExit(f"Missing synthetic {name} detections: {expected - found}")
        print("Synthetic JS and TypeScript: SQL, SSRF, traversal, command and XSS checks passed")


def main():
    root = Path(__file__).resolve().parents[1] / "semgrep_rules/community/njsscan"
    manifest = json.loads((root / "manifest.json").read_text())
    expected = {row["path"] for row in manifest["files"]}
    actual = {str(path.relative_to(root)) for path in (root / "rules").rglob("*") if path.is_file()}
    if actual != expected:
        raise SystemExit("Community rule inventory mismatch")
    count = 0
    for row in manifest["files"] + manifest["notices"]:
        path = root / row["path"]
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise SystemExit("Community rule path is unsafe")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise SystemExit(f"Community rule integrity mismatch: {row['path']}")
        if row["path"] in expected:
            count += len(re.findall(rb"(?m)^\s*- id:", data))
    if count != manifest["rule_count"] or len(expected) != manifest["rule_file_count"]:
        raise SystemExit("Community rule count mismatch")
    print(f"Verified {count} community rules in {len(expected)} files; source {manifest['commit']}")
    if "--smoke" in sys.argv[1:]:
        smoke(root)


if __name__ == "__main__":
    main()
