from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low"]
Verdict = Literal["APPROVED", "REVIEW", "BLOCKED"]


class ReviewRequest(BaseModel):
    diff: str = Field(max_length=1_000_000)
    repo: str = "acme/payments-api"
    use_memory: bool = True


class Citation(BaseModel):
    id: str
    type: str
    text: str
    author: str = "Unknown"
    date: str = "Undated"
    confidence: float = Field(ge=0, le=1)
    tags: list[str] = Field(default_factory=list)
    status: str | None = None
    superseded_by: str | None = None


class ReviewFinding(BaseModel):
    id: str
    file: str
    line: int = Field(ge=1)
    detector_id: str | None = None
    issue: str
    severity: Severity
    reasoning: str
    patch: str = ""
    cited_memory_ids: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    grounding_note: str | None = None
    feedback: Literal["accepted", "dismissed"] | None = None


class ReviewResponse(BaseModel):
    verdict: Verdict
    findings: list[ReviewFinding]
    memories_recalled: list[Citation]
    recall_latency_ms: float | None = None
    analysis_mode: Literal["groq", "deterministic", "no-memory"]
    message: str


class FeedbackRequest(BaseModel):
    memory_ids: list[str] = Field(default_factory=list)
    finding_id: str
    issue: str
    repo: str = "acme/payments-api"
    author: str = "PR reviewer"
    accepted: bool


class RetirementRequest(BaseModel):
    memory_id: str
    reason: str
    repo: str = "acme/payments-api"
    author: str = "PR reviewer"


class TeachRuleRequest(BaseModel):
    text: str = Field(min_length=12, max_length=4000)
    author: str = Field(min_length=1, max_length=120)
    repo: str = "acme/payments-api"
    module: str = "general"
    severity: Severity = "medium"
    supersedes_memory_id: str | None = None


class ImportRequest(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)
    author: str = "Imported team history"
    repo: str = "acme/payments-api"
    source_type: Literal["incident", "rule", "review_feedback", "outcome"] = "incident"


class ReflectRequest(BaseModel):
    query: str = "What recurring incident causes should this team prevent?"
    repo: str = "acme/payments-api"


class PatchRequest(BaseModel):
    finding_id: str
    patch: str


class LLMFinding(BaseModel):
    file: str
    line: int = Field(ge=1)
    issue: str = Field(min_length=5)
    cited_memory_ids: list[str] = Field(default_factory=list)
    severity: Severity
    reasoning: str = Field(min_length=5)
    patch: str = ""


class LLMReview(BaseModel):
    verdict: Verdict
    findings: list[LLMFinding]
