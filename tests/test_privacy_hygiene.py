"""Privacy and repository hygiene gate for tracked public files."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SELF_PATH = Path(__file__).resolve()

_BINARY_EXTS = {
    ".gif",
    ".gz",
    ".ico",
    ".jpeg",
    ".jpg",
    ".pdf",
    ".png",
    ".pyc",
    ".zip",
}

_SKIP_DIRS = {
    ".eggs",
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "archive",
    "build",
    "dist",
    "venv",
}

# Split literals prevent this test file from self-matching naive text greps.
_FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("local-workspace-root", re.compile(r"C:[\\/]" + "claude" + "OS", re.I)),
    ("local-projects-path", re.compile("Pro" + r"jects\\", re.I)),
    ("private-library-acronym", re.compile(r"\b" + "C" + r"KN\b", re.I)),
    ("private-library-queue", re.compile("queued_" + "ckn", re.I)),
    ("internal-workflow-dir", re.compile("ad" + "ws/", re.I)),
    ("internal-handoff-doc", re.compile("NEXT-" + r"SESSION\.md", re.I)),
    ("internal-archive-doc", re.compile("ARCH" + r"IVE\.md", re.I)),
    ("internal-state-doc", re.compile("STA" + r"TE\.md", re.I)),
    ("hardcoded-win-users", re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+", re.I)),
    ("hardcoded-mac-user", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("hardcoded-linux-home", re.compile(r"/home/(?!you\b|user\b)[A-Za-z0-9._-]+/")),
    (
        "personal-email-domain",
        re.compile(
            r"[A-Za-z0-9._%+-]+@(?:gmail|outlook|hotmail|yahoo|icloud|protonmail)\.com",
            re.I,
        ),
    ),
    (
        "secret-token-prefix",
        re.compile(
            r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{16,})\b"
        ),
    ),
]


def _tracked_files() -> list[tuple[str, Path]]:
    if (REPO_ROOT / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files", "-z"],
            capture_output=True,
            check=True,
        )
        rels = [
            raw.decode("utf-8", errors="surrogateescape")
            for raw in proc.stdout.split(b"\x00")
            if raw
        ]
        assert rels, "git ls-files returned no tracked files"
        return [(rel, REPO_ROOT / rel) for rel in sorted(rels)]

    files: list[tuple[str, Path]] = []
    for path in sorted(REPO_ROOT.rglob("*")):
        if any(part in _SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        files.append((path.relative_to(REPO_ROOT).as_posix(), path))
    return files


def _scan_path(rel: str) -> list[str]:
    findings: list[str] = []
    for label, rx in _FORBIDDEN_PATTERNS:
        if rx.search(rel):
            findings.append(f"{rel}:path matched [{label}]")
    return findings


def _scan_text(rel: str, text: str) -> list[str]:
    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for label, rx in _FORBIDDEN_PATTERNS:
            if rx.search(line):
                findings.append(f"{rel}:{lineno} matched [{label}]: {line.strip()[:120]}")
    return findings


def test_tracked_files_pass_privacy_hygiene() -> None:
    findings: list[str] = []
    scanned = 0

    for rel, path in _tracked_files():
        if not path.is_file():
            continue
        if path.resolve() == SELF_PATH:
            continue

        findings.extend(_scan_path(rel))

        if path.suffix.lower() in _BINARY_EXTS:
            continue

        raw = path.read_bytes()
        if b"\x00" in raw:
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue

        scanned += 1
        findings.extend(_scan_text(rel, text))

    assert scanned > 0, "expected to scan at least one tracked text file"
    assert not findings, "Privacy hygiene violations found:\n" + "\n".join(findings)


def test_privacy_scanner_catches_forbidden_tokens_and_allows_benign_text() -> None:
    bad_samples = [
        ("local-workspace-root", "C:\\" + "claude" + "OS\\notes.md"),
        ("local-projects-path", "Pro" + "jects\\tools\\private"),
        ("private-library-acronym", "No " + "C" + "KN access here"),
        ("private-library-queue", "status: queued_" + "ckn"),
        ("internal-workflow-dir", "see ad" + "ws/run.py"),
        ("internal-handoff-doc", "update NEXT-" + "SESSION.md"),
        ("internal-archive-doc", "see ARCH" + "IVE.md"),
        ("internal-state-doc", "rewrite STA" + "TE.md"),
    ]
    for expected_label, sample in bad_samples:
        hits = _scan_text("sample.md", sample)
        assert any(f"[{expected_label}]" in h for h in hits), (
            f"expected [{expected_label}] to match sample"
        )

    assert _scan_path("ARCH" + "IVE.md")
    assert _scan_path("STA" + "TE.md")
    assert _scan_path("NEXT-" + "SESSION.md")

    benign = (
        "The reference list, acknowledgements, funding and headers are dropped.\n"
        'Read "/home/you/.paperfetch/cache/10.1371%2Fjournal.pone.0000308/text.txt".\n'
    )
    assert _scan_text("README.md", benign) == []
