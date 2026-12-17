from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

HUNK_START = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
CODE_SUFFIXES = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt",
    ".cs", ".cpp", ".c", ".h", ".hpp", ".rb", ".php", ".swift", ".scala",
    ".sql", ".sh", ".vue", ".svelte",
}


@dataclass
class DiffFile:
    path: str
    additions: list[tuple[int, str]] = field(default_factory=list)
    hunks: list[list[tuple[int, str]]] = field(default_factory=list)
    is_code: bool = False


def parse_unified_diff(diff: str) -> list[DiffFile]:
    files: list[DiffFile] = []
    current: DiffFile | None = None
    current_line: int | None = None
    current_hunk: list[tuple[int, str]] | None = None

    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            if path == "/dev/null":
                continue
            if path.startswith("b/"):
                path = path[2:]
            current = DiffFile(
                path=path,
                is_code=PurePosixPath(path).suffix.lower() in CODE_SUFFIXES,
            )
            files.append(current)
            current_line = None
            current_hunk = None
            continue

        hunk_match = HUNK_START.match(raw)
        if hunk_match:
            if current is None:
                continue
            current_line = int(hunk_match.group(1))
            current_hunk = []
            current.hunks.append(current_hunk)
            continue

        if current is None or current_line is None or raw.startswith("\\ No newline"):
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            row = (current_line, raw[1:])
            current.additions.append(row)
            if current_hunk is not None:
                current_hunk.append(row)
            current_line += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            continue
        elif raw.startswith(" "):
            current_line += 1

    return files


def changed_line_chunks(
    file: DiffFile,
    limit: int = 160,
    max_chars: int = 12_000,
) -> list[list[tuple[int, str]]]:
    if limit < 1 or max_chars < 1:
        raise ValueError("Chunk limits must be positive.")
    chunks: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    current_chars = 0
    for line, text in file.additions:
        safe_text = text[:max_chars] + " [line truncated for model context]" if len(text) > max_chars else text
        if current and (len(current) >= limit or current_chars + len(safe_text) > max_chars):
            chunks.append(current)
            current = []
            current_chars = 0
        current.append((line, safe_text))
        current_chars += len(safe_text)
    if current:
        chunks.append(current)
    return chunks
