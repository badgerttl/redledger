#!/usr/bin/env python3
"""Exercise the packaged CLI with one harmless, offline synthetic match."""
import json
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    binary = os.environ.get("REDLEDGER_SEMGREP_BINARY", "/opt/semgrep/bin/semgrep")
    with tempfile.TemporaryDirectory(prefix="redledger-semgrep-smoke-") as temporary:
        root = Path(temporary)
        source = root / "source"
        source.mkdir()
        (source / "example.py").write_text('synthetic_marker("example")\n')
        rules = root / "rules.yml"
        rules.write_text("""rules:
  - id: synthetic-marker
    languages: [python]
    severity: INFO
    message: Synthetic packaging verification
    pattern: synthetic_marker(...)
""")
        environment = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": temporary,
            "TMPDIR": temporary,
            "LANG": "C.UTF-8",
            "SEMGREP_SEND_METRICS": "off",
            "SEMGREP_ENABLE_VERSION_CHECK": "0",
            "SEMGREP_SETTINGS_FILE": str(root / "settings.yml"),
            "SEMGREP_LOG_FILE": str(root / "semgrep.log"),
        }
        result = subprocess.run(
            [binary, "scan", "--config", str(rules), "--json", "--metrics=off",
             "--disable-version-check", "--no-git-ignore", str(source)],
            cwd=temporary, env=environment, capture_output=True, text=True, timeout=90,
        )
        if result.returncode:
            raise RuntimeError(f"Synthetic Semgrep scan failed: {result.stderr}")
        payload = json.loads(result.stdout)
        assert not payload.get("errors"), payload.get("errors")
        assert len(payload["results"]) == 1, payload
        assert payload["results"][0]["check_id"].endswith("synthetic-marker"), payload
        assert payload["version"] == "1.190.0", payload["version"]
        print("Semgrep 1.190.0 offline synthetic runtime: passed")


if __name__ == "__main__":
    main()
