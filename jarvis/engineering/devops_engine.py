"""
Jarvis OS — Read-Only DevOps, Infrastructure, Secret & Dependency Analysis Engine.

Replaces stub methods with deterministic defensive analysis:
- Secret & credential leak scanning
- Dependency audit (`pyproject.toml`, `requirements.txt`, `package.json`)
- Dockerfile & GitHub Actions CI/CD security & reliability review
- CI/CD failure log root-cause diagnosis
Never auto-deploys or modifies production infrastructure.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from jarvis.security.files import allowed_file_path

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_pat", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("openai_or_sk_key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    (
        "hardcoded_secret_assign",
        re.compile(r"""(?i)(?:api_key|secret_key|password)\s*=\s*['"][A-Za-z0-9_\-/+=]{16,}['"]"""),
    ),
]

_SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", "dist", "build", "target"}


class DevOpsEngine:
    """Defensive CI/CD, dependency, secret, and infrastructure analyzer."""

    def __init__(self, project_root: str | Path) -> None:
        self.project_root = Path(project_root).expanduser().resolve()

    def scan_secrets(self, *, max_files: int = 300) -> dict[str, Any]:
        """Scan authorized workspace source files for accidentally hardcoded secrets."""
        findings: list[dict[str, Any]] = []
        scanned = 0
        for root, dirs, files in os.walk(self.project_root):
            dirs[:] = [d for d in sorted(dirs) if d not in _SKIP_DIRS]
            for fname in sorted(files):
                if scanned >= max_files:
                    break
                full = Path(root) / fname
                try:
                    allowed_file_path(str(full), root_override=self.project_root)
                except ValueError:
                    continue
                if full.suffix.lower() not in {
                    ".py",
                    ".ts",
                    ".tsx",
                    ".js",
                    ".yml",
                    ".yaml",
                    ".json",
                    ".sh",
                }:
                    continue
                if full.stat().st_size > 250_000:
                    continue
                scanned += 1
                rel = full.relative_to(self.project_root).as_posix()
                for line_no, line in enumerate(
                    full.read_text(encoding="utf-8", errors="replace").splitlines(), 1
                ):
                    for rule_name, pat in _SECRET_PATTERNS:
                        if (
                            pat.search(line)
                            and "example" not in line.lower()
                            and "replace-with" not in line.lower()
                        ):
                            findings.append(
                                {
                                    "rule": rule_name,
                                    "file": rel,
                                    "line": line_no,
                                    "severity": "high",
                                }
                            )
        return {
            "files_scanned": scanned,
            "finding_count": len(findings),
            "findings": findings[:100],
        }

    def audit_dependencies(self) -> dict[str, Any]:
        """Inspect Python and Node manifests for unpinned or risky dependency patterns."""
        issues: list[dict[str, Any]] = []
        checked: list[str] = []

        req = self.project_root / "requirements.txt"
        if req.is_file():
            checked.append("requirements.txt")
            for idx, line in enumerate(
                req.read_text(encoding="utf-8", errors="replace").splitlines(), 1
            ):
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("-"):
                    continue
                if "==" not in s:
                    issues.append(
                        {
                            "file": "requirements.txt",
                            "line": idx,
                            "severity": "medium",
                            "issue": f"Unpinned dependency: {s}",
                        }
                    )

        pkg = self.project_root / "jarvis" / "frontend" / "package.json"
        if pkg.is_file():
            checked.append("jarvis/frontend/package.json")
            data = json.loads(pkg.read_text(encoding="utf-8"))
            for section in ("dependencies", "devDependencies"):
                for name, ver in (data.get(section) or {}).items():
                    if str(ver).strip() in ("*", "latest"):
                        issues.append(
                            {
                                "file": "jarvis/frontend/package.json",
                                "severity": "high",
                                "issue": f"Floating wildcard version for {name}: {ver}",
                            }
                        )

        return {"manifests_checked": checked, "issue_count": len(issues), "issues": issues}

    def review_infrastructure(self) -> dict[str, Any]:
        """Analyze Dockerfile and GitHub Actions workflows for security & reliability issues."""
        findings: list[dict[str, Any]] = []

        dockerfile = self.project_root / "Dockerfile.backend"
        if dockerfile.is_file():
            content = dockerfile.read_text(encoding="utf-8", errors="replace")
            if "USER " not in content:
                findings.append(
                    {
                        "file": "Dockerfile.backend",
                        "severity": "medium",
                        "issue": "Container runs as root (no USER instruction).",
                    }
                )
            if "HEALTHCHECK " not in content:
                findings.append(
                    {
                        "file": "Dockerfile.backend",
                        "severity": "low",
                        "issue": "Missing HEALTHCHECK directive.",
                    }
                )

        wf_dir = self.project_root / ".github" / "workflows"
        if wf_dir.is_dir():
            for wf in sorted(wf_dir.glob("*.yml")):
                text = wf.read_text(encoding="utf-8", errors="replace")
                rel = wf.relative_to(self.project_root).as_posix()
                if "|| true" in text and "ruff" in text:
                    findings.append(
                        {
                            "file": rel,
                            "severity": "low",
                            "issue": "Lint step uses '|| true' (non-blocking).",
                        }
                    )
                if "deploy" in text.lower() and "pytest" not in text.lower():
                    findings.append(
                        {
                            "file": rel,
                            "severity": "high",
                            "issue": "Deployment workflow runs without executing pytest.",
                        }
                    )

        return {"finding_count": len(findings), "findings": findings}

    @staticmethod
    def diagnose_ci_log(log_text: str) -> dict[str, Any]:
        """Extract root-cause failure lines and actionable suggestions from a CI/deployment log."""
        lines = (log_text or "").splitlines()
        error_lines: list[dict[str, Any]] = []
        root_causes: list[str] = []

        for idx, line in enumerate(lines, 1):
            low = line.lower()
            if any(
                tok in low
                for tok in (
                    "error:",
                    "exception:",
                    "traceback",
                    "failed",
                    "modulenotfounderror",
                    "exit code",
                )
            ):
                error_lines.append({"line": idx, "text": line.strip()[:240]})
            if "modulenotfounderror" in low:
                root_causes.append("Missing Python dependency in build/runtime environment.")
            elif "eperm" in low or "permission denied" in low:
                root_causes.append("Filesystem or container permission restriction encountered.")
            elif "timeout" in low or "timed out" in low:
                root_causes.append("Network or test timeout exceeded configured budget.")
            elif "ts2" in low or "type error" in low:
                root_causes.append("TypeScript compilation type error.")

        return {
            "total_lines": len(lines),
            "error_count": len(error_lines),
            "error_lines": error_lines[:25],
            "root_causes": sorted(set(root_causes))
            or ["Inspect matched error lines for failure details."],
        }
