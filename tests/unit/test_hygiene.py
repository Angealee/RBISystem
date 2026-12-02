"""Source-level safety rules: no secrets in the code, none in the log, none in Git."""

import ast
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE_FOLDERS = ("app", "scripts", "database")
SECRET_PATTERNS = {
    "a bcrypt hash": re.compile(r"\$2[aby]\$\d\d\$[./A-Za-z0-9]{53}"),
    "a password in the code": re.compile(
        r"""\b[a-z_]*(password|passwd|pwd|secret|api_key|token)[a-z_]*\s*=\s*["'][^"'\s{}]{8,}["']"""),
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
SKIP_FOLDERS = {".venv", ".git", "__pycache__", ".pytest_cache", "backups", "build", "dist"}


def _source_files():
    for folder in CODE_FOLDERS:
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".sql", ".ini", ".json", ".env"} \
                    and not SKIP_FOLDERS & set(path.parts):
                yield path
    yield ROOT / "main.py"


def test_no_secret_is_written_in_the_code():
    found = []
    for path in _source_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                found.append(f"{path.relative_to(ROOT)}: {name}")
    assert found == []


def test_the_secret_scan_would_notice_a_leak():
    assert SECRET_PATTERNS["a password in the code"].search('db_password = "hunter2hunter2"')
    assert SECRET_PATTERNS["a bcrypt hash"].search("$2b$12$" + "a" * 53)
    assert not SECRET_PATTERNS["a password in the code"].search('password = get_password(account)')


def test_the_log_never_receives_a_password():
    """No logging call may mention a password, a hash or an SQL parameter list."""
    offenders = []
    for path in (ROOT / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"debug", "info", "warning", "error", "exception",
                                           "critical"}
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "log"):
                continue
            text = ast.unparse(node).lower()
            if any(word in text for word in ("password", "passwd", "hash", "params", "secret")):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_git_does_not_track_private_files():
    try:
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        return                                  # not a Git checkout: nothing to check
    private = [name for name in tracked
               if name == "i.env" or name.endswith((".rbibackup", ".sha256", ".env"))
               and name != "i.env.example"
               or (name.startswith("backups/") and name != "backups/.gitkeep")
               or name.startswith(".venv/") or name.endswith("settings.local.json")]
    assert private == []


def test_the_ignore_file_covers_private_files():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for line in ("i.env", "backups/*", ".venv/", ".claude/settings.local.json"):
        assert line in text
