from __future__ import annotations

import re
from dataclasses import dataclass

from backend.detectors.parser import DiffFile
from backend.models import Severity


@dataclass(frozen=True)
class DetectedIssue:
    rule_id: str
    file: str
    line: int
    issue: str
    severity: Severity
    reasoning: str
    patch: str


def detect(file: DiffFile) -> list[DetectedIssue]:
    if not file.is_code:
        return []
    additions = file.additions
    source = "\n".join(text for _, text in additions)
    issues: list[DetectedIssue] = []

    def add(rule_id: str, pattern: str, issue: str, severity: Severity, reasoning: str, patch: str) -> None:
        regex = re.compile(pattern, re.IGNORECASE)
        for line, text in additions:
            if rule_id == "http-timeout" and re.search(r"\btimeout\s*=", text, re.IGNORECASE):
                continue
            if regex.search(text):
                issues.append(DetectedIssue(rule_id, file.path, line, issue, severity, reasoning, patch))

    add(
        "http-timeout",
        r"\b(?:requests|httpx|urllib3)\.(?:get|post|put|delete|patch|request)\s*\(",
        "Outbound HTTP request has no explicit timeout.",
        "high",
        "A stalled upstream can pin workers indefinitely and exhaust the request pool.",
        "Add an explicit timeout appropriate to the upstream SLA, for example timeout=10.",
    )
    add(
        "raw-exception",
        r"(?:detail|response)\s*=\s*(?:str\s*\(\s*(?:e|exc|err|error)\s*\)|repr\s*\(\s*(?:e|exc|err|error)\s*\)|(?:e|exc|err|error)\.args)",
        "Raw exception details are exposed to the caller.",
        "high",
        "Exception text can disclose internal paths, identifiers, SQL, or upstream response details.",
        "Return a stable public error message and log the exception with a request correlation ID.",
    )
    add(
        "unbounded-retry",
        r"\bwhile\s+True\s*:|\bwhile\s*\(\s*true\s*\)|for\s+\w+\s+in\s+itertools\.count\s*\(",
        "Retry loop has no visible attempt or elapsed-time bound.",
        "high",
        "An unavailable dependency can create an unbounded retry storm and amplify an outage.",
        "Set a maximum attempt count, backoff, jitter, and a total retry deadline.",
    )

    if "typescript" in file.path.lower() or file.path.endswith((".ts", ".tsx", ".js", ".jsx")):
        for line, text in additions:
            if re.search(r"\bfetch\s*\(", text) and not re.search(
                r"AbortSignal\.timeout|signal\s*:", source, re.IGNORECASE
            ):
                issues.append(
                    DetectedIssue(
                        "http-timeout",
                        file.path,
                        line,
                        "fetch call has no abort deadline.",
                        "high",
                        "A fetch promise can remain pending and retain UI or worker resources without an abort signal.",
                        "Pass signal: AbortSignal.timeout(10000) or an AbortController with a bounded timer.",
                    )
                )

    for line, text in additions:
        if re.search(r"\b(?:logger|logging)\.\w+\s*\(", text, re.IGNORECASE) and re.search(
            r"\b(?:password|secret|api[_-]?key|access[_-]?token|authorization|refresh[_ -]?token)\b",
            text,
            re.IGNORECASE,
        ):
            issues.append(
                DetectedIssue(
                    "secret-log",
                    file.path,
                    line,
                    "A log statement may include a credential or secret.",
                    "critical",
                    "Credential-bearing log fields persist in observability systems and are widely accessible.",
                    "Redact credentials and log only a stable identifier or a boolean indicating presence.",
                )
            )
            break
    add(
        "secret-log",
        r"(?:logger|logging)\.\w+\s*\([^)]*(?:password|secret|api[_-]?key|access[_-]?token|authorization)",
        "A log statement may include a credential or secret.",
        "critical",
        "Credential-bearing log fields persist in observability systems and are widely accessible.",
        "Redact credentials and log only a stable identifier or a boolean indicating presence.",
    )
    add(
        "query-all",
        r"\.query\s*\(.*\)\s*\.all\s*\(",
        "Database query materializes every matching row without pagination.",
        "medium",
        "As the table grows, loading every row can cause high memory use and slow responses.",
        "Apply a bounded page size and cursor/offset pagination before materializing results.",
    )
    add(
        "unbounded-select",
        r"\bSELECT\b(?:(?!\bLIMIT\b).)*$",
        "SQL SELECT has no LIMIT in the added statement.",
        "medium",
        "The query can return an unbounded result set as the underlying table grows.",
        "Add a bounded LIMIT and expose pagination to callers.",
    )

    for line, text in additions:
        if re.search(r"\bfor\s+\w+\s+in\b", text) and re.search(r"\.(?:query|execute|filter)\s*\(", source):
            issues.append(
                DetectedIssue(
                    "n-plus-one",
                    file.path,
                    line,
                    "A loop appears to issue a database query for each item.",
                    "high",
                    "Per-item queries scale with the number of records and can overload the database.",
                    "Fetch related rows in one query (for example with an IN clause or eager loading).",
                )
            )
            break

    for line, text in additions:
        if re.search(r"@(?:app|router)\.post\s*\(", text) and not re.search(
            r"Idempotency[-_]Key|idempotency_key", source, re.IGNORECASE
        ):
            issues.append(
                DetectedIssue(
                    "missing-idempotency",
                    file.path,
                    line,
                    "New POST endpoint does not visibly enforce an idempotency key.",
                    "medium",
                    "Retries after a client timeout could create the same side effect more than once.",
                    "Require and persist an Idempotency-Key scoped to the caller and operation.",
                )
            )
            break
    return _dedupe(issues)


def _dedupe(issues: list[DetectedIssue]) -> list[DetectedIssue]:
    unique: dict[tuple[str, str, int], DetectedIssue] = {}
    for issue in issues:
        unique[(issue.rule_id, issue.file, issue.line)] = issue
    return list(unique.values())
