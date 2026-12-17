export type Severity = "critical" | "high" | "medium" | "low";

export interface Citation {
  id: string;
  type: string;
  text: string;
  author: string;
  date: string;
  confidence: number;
  tags: string[];
  status: string | null;
  superseded_by: string | null;
}

export interface Finding {
  id: string;
  file: string;
  line: number;
  detector_id: string | null;
  issue: string;
  severity: Severity;
  reasoning: string;
  patch: string;
  cited_memory_ids: string[];
  citations: Citation[];
  grounding_note: string | null;
  feedback: "accepted" | "dismissed" | null;
}

export interface ReviewResponse {
  verdict: "APPROVED" | "REVIEW" | "BLOCKED";
  findings: Finding[];
  memories_recalled: Citation[];
  recall_latency_ms: number | null;
  analysis_mode: "groq" | "deterministic" | "no-memory";
  message: string;
}

export interface Preset {
  id: string;
  title: string;
  author: string;
  diff: string;
  expected_issue: string | null;
}

export interface Health {
  status: string;
  memory_backend: string;
  memory_label: string;
  groq_configured: boolean;
  bank_id: string;
}

export interface EvalReport {
  memory_on: {
    precision: number;
    recall: number;
    cited_recall: number;
    citation_grounding_rate: number | null;
    true_positives: number;
    false_positives: number;
    false_negatives: number;
    grounding_valid: boolean;
  };
  memory_off: {
    precision: number;
    recall: number;
    cited_recall: number;
    citation_grounding_rate: number | null;
    true_positives: number;
    false_positives: number;
    false_negatives: number;
    grounding_valid: boolean;
  };
  fixture_count: number;
}

export interface ReplayPoint {
  reviewed: number;
  on_caught: boolean;
  off_caught: boolean;
  on_cited_incident: boolean;
  on_false_positives: number;
  caught_with_context: number;
}
