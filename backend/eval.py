from __future__ import annotations

import json
from typing import Any

from backend.data.seed import PR_FIXTURES
from backend.memory.local import memory_service
from backend.review.pipeline import review_diff


def _is_true_positive(expected: str | None, findings: list[Any]) -> bool:
    if expected is None:
        return False
    return any(finding.detector_id == expected for finding in findings)


def score_batch(cases: list[tuple[str | None, list[Any], set[str]]]) -> dict[str, Any]:
    tp = sum(_is_true_positive(expected, findings) for expected, findings, _ in cases)
    fp = sum(len(findings) for _, findings, _ in cases) - tp
    fn = sum(
        1
        for expected, findings, _ in cases
        if expected is not None and not _is_true_positive(expected, findings)
    )
    cited_ids = [
        memory_id
        for _, findings, _ in cases
        for finding in findings
        for memory_id in finding.cited_memory_ids
    ]
    grounded_count = sum(
        memory_id in recalled
        for _, findings, recalled in cases
        for finding in findings
        for memory_id in finding.cited_memory_ids
    )
    grounded = grounded_count == len(cited_ids)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    grounding = grounded_count / len(cited_ids) if cited_ids else None
    expected_count = sum(expected is not None for expected, _, _ in cases)
    cited_tp = sum(
        any(
            finding.detector_id == expected
            and any(
                citation.type == "incident" and citation.id in recalled
                for citation in getattr(finding, "citations", [])
            )
            for finding in findings
        )
        for expected, findings, recalled in cases
        if expected is not None
    )
    return {
        "precision": precision,
        "recall": recall,
        "cited_recall": cited_tp / expected_count if expected_count else 1.0,
        "citation_grounding_rate": grounding,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "grounding_valid": grounded,
    }


def evaluate(use_memory: bool, memory: object | None = None) -> dict[str, Any]:
    memory_override = memory or (memory_service() if use_memory else None)
    cases: list[tuple[str | None, list[Any], set[str]]] = []
    for fixture in PR_FIXTURES:
        result = review_diff(
            fixture["diff"],
            repo="acme/payments-api",
            use_memory=use_memory,
            use_llm=False,
            memory_override=memory_override,
        )
        cases.append(
            (
                fixture["known_issue"] if fixture["expected"] else None,
                result.findings,
                {item.id for item in result.memories_recalled},
            )
        )
    return score_batch(cases)


def _percent(value: float | None) -> str:
    return "N/A" if value is None else f"{value * 100:.1f}%"


def print_results(on: dict[str, Any], off: dict[str, Any]) -> None:
    print("| Memory | Precision | Recurring issue recall | Cited incident recall | Citation grounding |")
    print("|---|---:|---:|---:|---:|")
    print(
        f"| ON | {_percent(on['precision'])} | {_percent(on['recall'])} | "
        f"{_percent(on['cited_recall'])} | "
        f"{_percent(on['citation_grounding_rate'])} |"
    )
    print(
        f"| OFF | {_percent(off['precision'])} | {_percent(off['recall'])} | "
        f"{_percent(off['cited_recall'])} | "
        f"{_percent(off['citation_grounding_rate'])} |"
    )
    print(
        f"Cases: {len(PR_FIXTURES)} synthetic PR fixtures; "
        f"ON grounding valid: {on['grounding_valid']}; OFF grounding valid: {off['grounding_valid']}."
    )


if __name__ == "__main__":
    memory = memory_service()
    on_result = evaluate(True, memory=memory)
    off_result = evaluate(False)
    print_results(on_result, off_result)
    print(json.dumps({"memory_on": on_result, "memory_off": off_result}, indent=2))
