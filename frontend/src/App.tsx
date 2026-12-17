import { ChangeEvent, FormEvent, useEffect, useMemo, useState } from "react";
import { api, streamEvents } from "./api";
import type { Citation, EvalReport, Finding, Health, Preset, ReplayPoint, ReviewResponse } from "./types";

type DiffRow = { file: string; line: number | null; kind: string; text: string };
type ReflectSource = { id: string; type: string; text: string; author: string; date: string };

function diffRows(diff: string): DiffRow[] {
  const rows: DiffRow[] = [];
  let file = "working tree";
  let line: number | null = null;
  for (const text of diff.split("\n")) {
    if (text.startsWith("+++ b/")) {
      file = text.slice(6);
      rows.push({ file, line: null, kind: "file", text });
    } else if (text.startsWith("@@ ")) {
      const match = text.match(/\+(\d+)/);
      line = match ? Number(match[1]) : null;
      rows.push({ file, line: null, kind: "hunk", text });
    } else if (text.startsWith("+") && !text.startsWith("+++")) {
      rows.push({ file, line, kind: "add", text: text.slice(1) });
      if (line !== null) line += 1;
    } else if (text.startsWith("-") && !text.startsWith("---")) {
      rows.push({ file, line: null, kind: "remove", text: text.slice(1) });
    } else if (text.startsWith(" ")) {
      rows.push({ file, line, kind: "context", text: text.slice(1) });
      if (line !== null) line += 1;
    } else if (text.trim()) {
      rows.push({ file, line: null, kind: "meta", text });
    }
  }
  return rows;
}

function typeLabel(type: string): string {
  return type.replaceAll("_", " ");
}

function percent(value: number | null): string {
  return value === null ? "N/A" : `${(value * 100).toFixed(1)}%`;
}

function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [selectedPreset, setSelectedPreset] = useState("");
  const [diff, setDiff] = useState("");
  const [repo, setRepo] = useState("acme/payments-api");
  const [useMemory, setUseMemory] = useState(true);
  const [review, setReview] = useState<ReviewResponse | null>(null);
  const [memories, setMemories] = useState<Citation[]>([]);
  const [loadingReview, setLoadingReview] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [patchPreview, setPatchPreview] = useState("");
  const [feedbackStatus, setFeedbackStatus] = useState<Record<string, "accepted" | "dismissed">>({});
  const [retirementMemory, setRetirementMemory] = useState("");
  const [author, setAuthor] = useState("Reviewer");
  const [ruleText, setRuleText] = useState("");
  const [ruleModule, setRuleModule] = useState("general");
  const [ruleSeverity, setRuleSeverity] = useState("medium");
  const [supersedes, setSupersedes] = useState("");
  const [reflectText, setReflectText] = useState("");
  const [reflectOutput, setReflectOutput] = useState("");
  const [reflectSources, setReflectSources] = useState<ReflectSource[]>([]);
  const [importText, setImportText] = useState("");
  const [importType, setImportType] = useState("incident");
  const [importProgress, setImportProgress] = useState("");
  const [importRetained, setImportRetained] = useState(false);
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);
  const [replayPoints, setReplayPoints] = useState<ReplayPoint[]>([]);
  const [replayProgress, setReplayProgress] = useState("");
  const [replayBank, setReplayBank] = useState("");

  const rows = useMemo(() => diffRows(diff), [diff]);
  const highlightedIds = useMemo(
    () => new Set(review?.findings.flatMap((finding) => finding.cited_memory_ids) ?? []),
    [review],
  );

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    Promise.all([api<Health>("/health"), api<Preset[]>("/presets")])
      .then(([status, samples]) => {
        setHealth(status);
        setPresets(samples);
        if (samples.length) {
          setSelectedPreset(samples[0].id);
          setDiff(samples[0].diff);
        }
      })
      .catch((cause: Error) => setError(cause.message));
    api<{ records: Citation[] }>(`/memories?query=timeout%20rule%20prior%20incident&repo=${encodeURIComponent(repo)}`)
      .then((result) => setMemories(result.records))
      .catch((cause: Error) => setError(cause.message));
    api<{ text?: string; created_at?: string } | null>("/reflect/latest")
      .then((result) => {
        if (result?.text) setReflectOutput(result.text);
      })
      .catch((cause: Error) => setError(cause.message));
  }, []);

  useEffect(() => {
    if (!repo.trim()) return;
    api<{ records: Citation[] }>(`/memories?query=timeout%20rule%20prior%20incident&repo=${encodeURIComponent(repo.trim())}`)
      .then((result) => setMemories(result.records))
      .catch((cause: Error) => setError(cause.message));
  }, [repo]);

  const resetError = () => {
    setError("");
    setNotice("");
  };

  const runReview = async () => {
    resetError();
    setLoadingReview(true);
    setPatchPreview("");
    try {
      const result = await api<ReviewResponse>("/review-pr", {
        method: "POST",
        body: JSON.stringify({ diff, repo, use_memory: useMemory }),
      });
      setReview(result);
      setMemories(result.memories_recalled);
      setFeedbackStatus({});
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Review request failed.");
    } finally {
      setLoadingReview(false);
    }
  };

  const choosePreset = (event: ChangeEvent<HTMLSelectElement>) => {
    const selected = presets.find((preset) => preset.id === event.target.value);
    setSelectedPreset(event.target.value);
    if (selected) {
      setDiff(selected.diff);
      setReview(null);
      setPatchPreview("");
    }
  };

  const sendFeedback = async (finding: Finding, accepted: boolean) => {
    resetError();
    setBusy(`feedback:${finding.id}`);
    try {
      const result = await api<{
        memories: { memory_id: string; confidence: number; suggest_retirement: boolean }[];
        message: string;
      }>("/feedback", {
        method: "POST",
        body: JSON.stringify({
          memory_ids: finding.cited_memory_ids,
          finding_id: finding.id,
          issue: finding.issue,
          repo,
          author,
          accepted,
        }),
      });
      const status = accepted ? "accepted" : "dismissed";
      setFeedbackStatus((current) => ({ ...current, [finding.id]: status }));
      setMemories((current) =>
        current.map((memory) => {
          const updated = result.memories.find((entry) => entry.memory_id === memory.id);
          return updated ? { ...memory, confidence: updated.confidence } : memory;
        }),
      );
      const proposal = result.memories.find((entry) =>
        entry.suggest_retirement &&
        finding.citations.some((citation) => citation.id === entry.memory_id && citation.type === "rule")
      );
      if (proposal) {
        setRetirementMemory(proposal.memory_id);
        setNotice("Repeated dismissals suggest this rule may be stale. Review the retirement proposal before acting.");
      } else {
        setNotice(result.message);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Feedback could not be retained.");
    } finally {
      setBusy("");
    }
  };

  const proposeRetirement = async () => {
    if (!retirementMemory) return;
    setBusy("retirement");
    try {
      await api("/retirement", {
        method: "POST",
        body: JSON.stringify({
          memory_id: retirementMemory,
          reason: "Repeated reviewer dismissals; human approval is still required.",
          repo,
          author,
        }),
      });
      setNotice("Retirement proposal retained for human review; the rule remains active.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Retirement proposal failed.");
    } finally {
      setBusy("");
    }
  };

  const submitRule = async (event: FormEvent) => {
    event.preventDefault();
    setBusy("teach");
    resetError();
    try {
      const result = await api<{ record: Citation }>("/teach-memory", {
        method: "POST",
        body: JSON.stringify({
          text: ruleText,
          author,
          repo,
          module: ruleModule,
          severity: ruleSeverity,
          supersedes_memory_id: supersedes || null,
        }),
      });
      setMemories((current) => {
        const next = [result.record, ...current.filter((item) => item.id !== result.record.id)];
        return supersedes
          ? next.map((item) => item.id === supersedes ? { ...item, superseded_by: result.record.id } : item)
          : next;
      });
      setNotice("Rule retained in Hindsight with author, date, module, repository, and severity metadata.");
      setRuleText("");
      setSupersedes("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The rule could not be retained.");
    } finally {
      setBusy("");
    }
  };

  const runReflect = async () => {
    setBusy("reflect");
    resetError();
    try {
      const result = await api<{ text: string; memory_ids: string[]; sources: ReflectSource[] }>("/reflect", {
        method: "POST",
        body: JSON.stringify({
          query: reflectText || "Synthesize recurring incident causes and current prevention guidance.",
          repo,
        }),
      });
      setReflectOutput(result.text);
      setReflectSources(result.sources);
      setNotice(`Hindsight reflect used ${result.memory_ids.length} cited memory source(s).`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Reflect failed.");
    } finally {
      setBusy("");
    }
  };

  const consumeImport = async (response: Response) => {
    setImportProgress("Starting retain processing…");
    await streamEvents(response, (event) => {
      if (event.type === "progress") {
        setImportProgress(`Retain ${event.index} of ${event.total} finished${event.end_to_end_ms ? ` · ${event.end_to_end_ms} ms` : ""}`);
      } else if (event.type === "error") {
        setImportProgress("");
        setError(String(event.message));
      } else if (event.type === "complete") {
        setImportProgress(`Imported ${event.total} history item(s).`);
        setImportRetained(true);
        setNotice("Imported history is available to future Hindsight recalls.");
      }
    });
  };

  const submitImport = async (event: FormEvent) => {
    event.preventDefault();
    resetError();
    setImportRetained(false);
    try {
      const response = await fetch("/api/import/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: importText, author, repo, source_type: importType }),
      });
      await consumeImport(response);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "History import failed.");
      setImportProgress("");
    }
  };

  const uploadImport = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    resetError();
    setImportRetained(false);
    const form = new FormData();
    form.append("file", file);
    form.append("author", author);
    form.append("repo", repo);
    form.append("source_type", importType);
    try {
      const response = await fetch("/api/import/upload", { method: "POST", body: form });
      await consumeImport(response);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "History upload failed.");
      setImportProgress("");
    }
  };

  const startReplay = async () => {
    resetError();
    setReplayPoints([]);
    setReplayProgress("Opening an isolated replay memory bank…");
    try {
      const response = await fetch("/api/replay", { method: "POST" });
      await streamEvents(response, (event) => {
        if (event.type === "start") {
          setReplayBank(String(event.bank_id));
          setReplayProgress(`Fast-forwarding ${event.total} events in ${event.bank_id}.`);
        } else if (event.type === "progress") {
          setReplayProgress(`${event.index} / ${event.total} · ${event.date} · ${event.title}`);
          if (event.chart) {
            setReplayPoints((current) => [...current, event.chart as ReplayPoint]);
          }
        } else if (event.type === "complete") {
          setReplayProgress("Replay complete. Results came from the live replay run.");
        } else if (event.type === "error") {
          setReplayProgress("");
          setError(String(event.message));
        }
      });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Replay failed.");
      setReplayProgress("");
    }
  };

  const runEval = async () => {
    resetError();
    setBusy("eval");
    try {
      setEvalReport(await api<EvalReport>("/eval", { method: "POST" }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Evaluation failed.");
    } finally {
      setBusy("");
    }
  };

  const seedDemo = async () => {
    resetError();
    setBusy("seed");
    try {
      const result = await api<{ message: string }>(
        `/seed-demo?repo=${encodeURIComponent(repo.trim())}`,
        { method: "POST" },
      );
      setNotice(result.message);
      const recalled = await api<{ records: Citation[] }>(
        `/memories?query=team%20rules%20incidents%20review%20feedback&repo=${encodeURIComponent(repo)}`,
      );
      setMemories(recalled.records);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Demo seed failed.");
    } finally {
      setBusy("");
    }
  };

  const resetDemo = async () => {
    resetError();
    setBusy("reset");
    try {
      const result = await api<{ message: string }>("/reset", { method: "POST" });
      setReview(null);
      setFeedbackStatus({});
      setEvalReport(null);
      setReplayPoints([]);
      setReplayProgress("");
      setRetirementMemory("");
      api<{ records: Citation[] }>(`/memories?query=timeout%20rule%20prior%20incident&repo=${encodeURIComponent(repo)}`)
        .then((result) => setMemories(result.records))
        .catch((cause: Error) => setError(cause.message));
      setNotice(result.message);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Demo reset failed.");
    } finally {
      setBusy("");
    }
  };

  const applyPatchPreview = (finding: Finding) => {
    setPatchPreview(patchPreview === finding.id ? "" : finding.id);
  };

  const copyPatch = async (patch: string) => {
    try {
      await navigator.clipboard.writeText(patch);
      setNotice("Unified diff copied to clipboard.");
    } catch {
      setError("Clipboard access was denied by the browser.");
    }
  };

  const handleReflectProposal = () => {
    setRuleText(reflectOutput.replace(/^.*?\n\n/s, "").slice(0, 1000));
    setRuleModule("general");
    setNotice("Review the proposed rule, then click Teach rule to approve and retain it.");
  };

  const recallCount = review?.memories_recalled.length ?? memories.length;

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#" aria-label="PR Guard home">
          <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
          <span>PR <b>GUARD</b></span>
        </a>
        <span className="top-separator" />
        <label className="repo-control">
          <span className="sr-only">Repository name</span>
          <span className="repo-glyph" aria-hidden="true">⌘</span>
          <input value={repo} onChange={(event) => setRepo(event.target.value)} />
          <span className="branch-label">main</span>
        </label>
        <div className="top-actions">
          <span className={`connection ${health?.memory_backend === "local" ? "stub" : ""}`}>
            <span className="status-dot" />
            {health?.memory_backend === "local" ? "LOCAL STUB" : "HINDSIGHT LIVE"}
          </span>
          <button className="quiet-button demo-badge" type="button" aria-label="Demo mode active">DEMO MODE</button>
          <button className="icon-button" type="button" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>
            {theme === "dark" ? "☼" : "◐"}
          </button>
          <button className="quiet-button reset-button" type="button" onClick={resetDemo} disabled={busy === "reset"}>
            {busy === "reset" ? "Resetting…" : "Reset demo"}
          </button>
        </div>
      </header>

      <main className="workspace">
        <section className="column input-column" aria-labelledby="input-heading">
          <div className="column-head">
            <div>
              <p className="eyebrow">01 / PULL REQUEST</p>
              <h1 id="input-heading">Review input</h1>
            </div>
            <span className="step-count">01</span>
          </div>

          <div className="form-field">
            <label htmlFor="preset">Load a scenario</label>
            <select id="preset" value={selectedPreset} onChange={choosePreset}>
              {presets.length === 0 && <option value="">Loading synthetic PRs…</option>}
              {presets.map((preset) => (
                <option key={preset.id} value={preset.id}>{preset.id.toUpperCase()} · {preset.title}</option>
              ))}
            </select>
          </div>

          <div className="diff-heading">
            <div>
              <label htmlFor="diff-input">Unified diff</label>
              <p>Paste a diff or select a scenario above.</p>
            </div>
            <span className="language-chip">PATCH</span>
          </div>
          <textarea
            id="diff-input"
            className="diff-input"
            spellCheck={false}
            aria-label="Pull request unified diff"
            value={diff}
            onChange={(event) => {
              setDiff(event.target.value);
              setReview(null);
            }}
            placeholder="Paste a unified diff…"
          />

          <div className="memory-toggle">
            <div>
              <span className="toggle-title">Team memory</span>
              <span className="toggle-help">Same review pass; recall only toggles.</span>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={useMemory}
              className={`switch ${useMemory ? "active" : ""}`}
              onClick={() => setUseMemory(!useMemory)}
            >
              <span />
              <span className="switch-label">{useMemory ? "ON" : "OFF"}</span>
            </button>
          </div>
          <button className="primary-button review-button" type="button" onClick={runReview} disabled={loadingReview || !diff.trim()}>
            {loadingReview ? <><span className="spinner" /> Reviewing diff…</> : <><span aria-hidden="true">↗</span> Review pull request</>}
          </button>

          <div className="diff-viewer-wrap">
            <div className="diff-viewer-head">
              <span>DIFF VIEW</span>
              <span>Inline findings</span>
            </div>
            <div className="diff-viewer" role="region" aria-label="Diff with inline review annotations" tabIndex={0}>
              {rows.length ? rows.map((row, index) => {
                const finding = review?.findings.find((item) => item.file === row.file && item.line === row.line);
                return (
                  <div key={`${row.file}-${row.line}-${index}`} className={`diff-row ${row.kind} ${finding ? "has-finding" : ""}`}>
                    <span className="line-number">{row.line ?? ""}</span>
                    <code>{row.text || " "}</code>
                    {finding && <span className={`inline-flag ${finding.severity}`}>! {finding.severity}</span>}
                  </div>
                );
              }) : <p className="empty-diff">Choose a preset or paste a diff to begin.</p>}
            </div>
          </div>
        </section>

        <section className="column findings-column" aria-labelledby="findings-heading">
          <div className="column-head findings-head">
            <div>
              <p className="eyebrow">02 / REVIEW RESULT</p>
              <h2 id="findings-heading">Review verdict</h2>
            </div>
            <span className="step-count">02</span>
          </div>

          {error && <div className="alert error-alert" role="alert"><span>!</span><p>{error}</p><button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}
          {notice && <div className="alert notice-alert" role="status"><span>✓</span><p>{notice}</p><button onClick={() => setNotice("")} aria-label="Dismiss message">×</button></div>}

          {loadingReview ? (
            <div className="review-loading" aria-live="polite">
              <span className="large-spinner" />
              <strong>Tracing changes against team memory</strong>
              <span>Detectors · Hindsight recall · Groq review</span>
            </div>
          ) : review ? (
            <div className="verdict-card">
              <div className={`verdict-banner ${review.verdict.toLowerCase()}`}>
                <div className="verdict-icon">{review.verdict === "BLOCKED" ? "!" : review.verdict === "APPROVED" ? "✓" : "↗"}</div>
                <div>
                  <span className="eyebrow">PR GUARD VERDICT</span>
                  <h3>{review.verdict}</h3>
                </div>
                <span className="verdict-memory">{review.findings.length} finding{review.findings.length === 1 ? "" : "s"}</span>
              </div>
              <div className="review-meta">
                <span className="analysis-pill">{review.analysis_mode === "groq" ? "GROQ + MEMORY" : review.analysis_mode === "deterministic" ? "DETERMINISTIC FALLBACK" : "MEMORY OFF"}</span>
                {review.recall_latency_ms !== null && <span>Recall {review.recall_latency_ms.toLocaleString()} ms</span>}
                <span>{recallCount} memories recalled</span>
              </div>
              <p className="result-message">{review.message}</p>
              {review.findings.length === 0 ? (
                <div className="no-findings">
                  <span className="no-findings-mark">✓</span>
                  <strong>No actionable findings</strong>
                  <p>No detector or review finding was produced for this diff.</p>
                </div>
              ) : (
                <div className="findings-list">
                  {review.findings.map((finding) => (
                    <article className="finding-card" key={finding.id}>
                      <div className="finding-topline">
                        <span className={`severity severity-${finding.severity}`}>{finding.severity}</span>
                        <span className="file-location"><code>{finding.file}</code><b>:{finding.line}</b></span>
                        {finding.detector_id && <span className="rule-id">{finding.detector_id}</span>}
                      </div>
                      <h3>{finding.issue}</h3>
                      <p className="finding-reason">{finding.reasoning}</p>
                      {finding.grounding_note && <p className="grounding-note">{finding.grounding_note}</p>}

                      {finding.citations.length > 0 ? (
                        <div className="finding-citations">
                          <div className="citation-label"><span className="citation-mark">↳</span> TEAM MEMORY THAT GROUNDED THIS</div>
                          {finding.citations.map((citation) => (
                            <div className={`citation-card ${citation.superseded_by ? "superseded" : ""}`} key={citation.id}>
                              <div className="citation-top">
                                <span className={`type-chip type-${citation.type}`}>{typeLabel(citation.type)}</span>
                                <span className="confidence">{Math.round(citation.confidence * 100)}% confidence</span>
                              </div>
                              <p>{citation.text}</p>
                              <div className="provenance"><b>{citation.author}</b><span>taught</span><time>{citation.date}</time><code>{citation.id.slice(0, 10)}</code></div>
                              {citation.superseded_by && <p className="superseded-note">Replaced by a newer team rule</p>}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="no-memory-citation">No grounded memory citation for this finding.</div>
                      )}

                      <div className="finding-actions">
                        <div className="feedback-actions" role="group" aria-label={`Feedback for ${finding.issue}`}>
                          <button
                            type="button"
                            className={`feedback-button ${feedbackStatus[finding.id] === "accepted" ? "selected" : ""}`}
                            onClick={() => sendFeedback(finding, true)}
                            disabled={busy === `feedback:${finding.id}`}
                          >✓ Accept</button>
                          <button
                            type="button"
                            className={`feedback-button dismiss ${feedbackStatus[finding.id] === "dismissed" ? "selected" : ""}`}
                            onClick={() => sendFeedback(finding, false)}
                            disabled={busy === `feedback:${finding.id}`}
                          >× Dismiss</button>
                        </div>
                        <button className="patch-button" type="button" onClick={() => applyPatchPreview(finding)}>
                          {patchPreview === finding.id ? "Hide patch" : "Apply patch"}
                          <span aria-hidden="true">↗</span>
                        </button>
                      </div>
                      {patchPreview === finding.id && (
                        <div className="patch-preview">
                          <div className="patch-preview-head"><span>UNIFIED DIFF PREVIEW</span><button type="button" onClick={() => copyPatch(finding.patch)}>Copy patch</button></div>
                          <pre>{finding.patch || "No safe one-line patch could be generated. Use the suggested remediation above."}</pre>
                          <p>Preview only — review the diff before applying it to your branch.</p>
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="empty-state">
              <div className="empty-orbit"><span /><span /><span /></div>
              <p className="eyebrow">MEMORY-AWARE CODE REVIEW</p>
              <h3>Not just what is wrong.<br />What happened last time.</h3>
              <p>Run a review to trace changed lines against incidents, current rules, and accepted feedback from this team.</p>
              <div className="empty-steps"><span>01 Detect</span><span>02 Recall</span><span>03 Ground</span></div>
            </div>
          )}

          {retirementMemory && (
            <div className="retirement-suggestion" role="status">
              <div><b>Retirement proposal</b><p>Dismissals suggest this memory may be stale. The rule stays active until a human approves a change.</p></div>
              <button type="button" onClick={proposeRetirement} disabled={busy === "retirement"}>{busy === "retirement" ? "Saving…" : "Propose retirement"}</button>
            </div>
          )}

          <section className="evaluation-panel" aria-labelledby="eval-heading">
            <div className="section-title-row">
              <div><p className="eyebrow">MEASURE, THEN TRUST</p><h3 id="eval-heading">Evaluation harness</h3></div>
              <button className="text-button" type="button" onClick={runEval} disabled={busy === "eval"}>{busy === "eval" ? "Running…" : "Run eval ↗"}</button>
            </div>
            {evalReport ? (
              <>
                <div className="eval-caption">Measured live from the scripted PR fixtures</div>
                <div className="eval-table" role="table" aria-label="Memory on and off evaluation">
                  <div className="eval-row eval-head" role="row"><span>Mode</span><span>Precision</span><span>Recall</span><span>Cited</span><span>Grounded</span></div>
                  {[["Memory ON", evalReport.memory_on], ["Memory OFF", evalReport.memory_off]].map(([label, values]) => {
                    const item = values as EvalReport["memory_on"];
                    return <div className="eval-row" role="row" key={label as string}><b>{label as string}</b><span>{percent(item.precision)}</span><span>{percent(item.recall)}</span><span>{percent(item.cited_recall)}</span><span>{percent(item.citation_grounding_rate)}</span></div>;
                  })}
                </div>
                <p className="eval-footnote">Source: {evalReport.fixture_count} synthetic PR fixtures. OFF intentionally has no citations.</p>
              </>
            ) : <p className="subtle-copy">No measurements yet. Run the harness to calculate precision, recurring-issue recall, cited incident recall, and citation grounding.</p>}
          </section>

          <section className="replay-panel" aria-labelledby="replay-heading">
            <div className="section-title-row">
              <div><p className="eyebrow">30-DAY FAST-FORWARD</p><h3 id="replay-heading">Replay the learning curve</h3></div>
              <button className="text-button" type="button" onClick={startReplay} disabled={replayProgress && !replayProgress.startsWith("Replay complete") ? true : false}>{replayProgress && !replayProgress.startsWith("Replay complete") ? "Replaying…" : "Replay 30 days ↗"}</button>
            </div>
            {replayProgress && <p className="replay-progress" aria-live="polite">{replayProgress}</p>}
            {replayPoints.length > 0 && <LearningChart points={replayPoints} />}
            {replayBank && <p className="eval-footnote">Isolated memory bank: <code>{replayBank}</code></p>}
          </section>
        </section>

        <aside className="column memory-column" aria-labelledby="memory-heading">
          <div className="column-head memory-head">
            <div>
              <p className="eyebrow">03 / TEAM MEMORY</p>
              <h2 id="memory-heading">What the team knows</h2>
            </div>
            <span className="memory-orb" aria-hidden="true"><i /><i /><i /></span>
          </div>
          {health?.memory_backend === "local" && <div className="stub-warning"><b>LOCAL STUB</b><span>{health.memory_label}</span></div>}
          <div className="memory-summary">
            <span className="memory-spark" aria-hidden="true">✳</span>
            <p>{review ? `${recallCount} recalled source${recallCount === 1 ? "" : "s"} for this review.` : "Hindsight recalls relevant team knowledge as changes arrive."}</p>
          </div>
          <div className="memory-summary-actions">
            <button
              className="secondary-button full-button"
              type="button"
              onClick={seedDemo}
              disabled={health?.memory_backend !== "hindsight" || busy === "seed"}
            >{busy === "seed" ? "Seeding Hindsight…" : "Seed demo memories"}</button>
          </div>

          <div className="memory-list" aria-live="polite">
            {memories.length ? memories.map((memory) => (
              <MemoryCard
                key={memory.id}
                memory={memory}
                highlighted={highlightedIds.has(memory.id)}
                onRetire={() => {
                  setRetirementMemory(memory.id);
                  setNotice("Review the retirement proposal before taking action.");
                }}
              />
            )) : <p className="empty-memory">Choose a PR or run a memory query to populate this panel.</p>}
          </div>

          <details className="side-form teach-form" open>
            <summary><span className="details-mark">+</span><span><b>Teach a rule</b><small>Approved knowledge becomes recallable</small></span></summary>
            <form onSubmit={submitRule}>
              <label htmlFor="rule-text">Team rule</label>
              <textarea id="rule-text" rows={3} value={ruleText} onChange={(event) => setRuleText(event.target.value)} placeholder="For payout APIs, require an idempotency key…" required minLength={12} />
              <div className="form-two">
                <div><label htmlFor="rule-author">Taught by</label><input id="rule-author" value={author} onChange={(event) => setAuthor(event.target.value)} required /></div>
                <div><label htmlFor="rule-module">Module</label><input id="rule-module" value={ruleModule} onChange={(event) => setRuleModule(event.target.value)} /></div>
              </div>
              <div className="form-two">
                <div><label htmlFor="rule-severity">Severity</label><select id="rule-severity" value={ruleSeverity} onChange={(event) => setRuleSeverity(event.target.value)}><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></div>
                <div><label htmlFor="supersedes">Supersedes</label><select id="supersedes" value={supersedes} onChange={(event) => setSupersedes(event.target.value)}><option value="">None</option>{memories.filter((memory) => memory.type === "rule" && !memory.superseded_by).map((memory) => <option key={memory.id} value={memory.id}>{memory.id.slice(0, 10)} · {memory.author}</option>)}</select></div>
              </div>
              <button className="secondary-button full-button" type="submit" disabled={busy === "teach" || ruleText.trim().length < 12}>{busy === "teach" ? <><span className="spinner" /> Retain processing…</> : "Approve & retain rule"}</button>
            </form>
          </details>

          <details className="side-form">
            <summary><span className="details-mark reflect-mark">↗</span><span><b>Reflect on incidents</b><small>Hindsight synthesis · proposal requires approval</small></span></summary>
            <div className="side-form-body">
              <label htmlFor="reflect-query">Question</label>
              <textarea id="reflect-query" rows={2} value={reflectText} onChange={(event) => setReflectText(event.target.value)} placeholder="What patterns should we prevent?" />
              <button className="secondary-button full-button" type="button" onClick={runReflect} disabled={busy === "reflect"}>{busy === "reflect" ? "Reflecting…" : "Reflect with Hindsight"}</button>
              {reflectOutput && <div className="reflect-output"><p>{reflectOutput}</p>{reflectSources.map((source) => <div className="reflect-source" key={source.id}><span>{typeLabel(source.type)}</span><b>{source.author}</b><time>{source.date}</time><code>{source.id.slice(0, 10)}</code></div>)}<button type="button" onClick={handleReflectProposal}>Propose rule ↗</button></div>}
              <p className="scheduled-label">Scheduled synthesis runs daily; latest output is shown when available.</p>
            </div>
          </details>

          <details className="side-form import-form">
            <summary><span className="details-mark import-mark">↓</span><span><b>Import team history</b><small>Post-mortems or review feedback</small></span></summary>
            <form className="side-form-body" onSubmit={submitImport}>
              <label htmlFor="history-text">Paste entries <span className="optional">(separate with ---)</span></label>
              <textarea id="history-text" rows={4} value={importText} onChange={(event) => setImportText(event.target.value)} placeholder="Paste incident notes, review comments, or rule changes…" />
              <div className="form-two">
                <div><label htmlFor="import-type">Entry type</label><select id="import-type" value={importType} onChange={(event) => setImportType(event.target.value)}><option value="incident">Incident</option><option value="rule">Rule</option><option value="review_feedback">Review feedback</option><option value="outcome">Outcome</option></select></div>
                <label className="upload-button" htmlFor="history-file">Upload .txt / .md<input id="history-file" type="file" accept=".txt,.md,.markdown,text/plain,text/markdown" onChange={uploadImport} /></label>
              </div>
              <button className="secondary-button full-button" type="submit" disabled={!importText.trim() || Boolean(importProgress)}>Import and retain</button>
              {importProgress && <p className="progress-copy" aria-live="polite"><span className="spinner" />{importProgress}</p>}
              {importRetained && <button className="text-button full-button" type="button" onClick={() => { setImportRetained(false); void runReview(); }}>Review current diff with new memories ↗</button>}
            </form>
          </details>

          <div className="memory-footer"><span className="lock-mark" aria-hidden="true">◈</span><span>One isolated bank per repository</span><code>{health?.bank_id ?? "connecting…"}</code></div>
        </aside>
      </main>
      <footer className="app-footer"><span>PR GUARD / TEAM MEMORY FOR CODE REVIEW</span><span>Every citation is checked against retrieved memory IDs.</span></footer>
    </div>
  );
}

function MemoryCard({ memory, highlighted, onRetire }: { memory: Citation; highlighted: boolean; onRetire: () => void }) {
  return (
    <article className={`memory-card ${highlighted ? "recalled" : ""} ${memory.superseded_by ? "superseded" : ""}`}>
      <div className="memory-card-head">
        <span className={`type-chip type-${memory.type}`}>{typeLabel(memory.type)}</span>
        {highlighted && <span className="recalled-label"><i /> CITED</span>}
        <span className="confidence">{Math.round(memory.confidence * 100)}%</span>
      </div>
      <p className="memory-text">{memory.text}</p>
      <div className="memory-provenance"><b>{memory.author}</b><span>·</span><time>{memory.date}</time></div>
      <div className="memory-card-bottom"><code title={memory.id}>{memory.id.slice(0, 14)}</code><span>{memory.tags.find((tag) => tag.startsWith("module:"))?.replace("module:", "") ?? "team"}</span></div>
      {memory.superseded_by ? (
        <div className="superseded-banner"><span>SUPERSEDED</span><span>replacement {memory.superseded_by.slice(0, 10)}</span></div>
      ) : memory.status === "stale" ? (
        <div className="superseded-banner stale-banner"><span>STALE · REVIEW</span><button type="button" onClick={onRetire}>Propose retirement ↗</button></div>
      ) : <div className="confidence-track" aria-label={`Memory confidence ${Math.round(memory.confidence * 100)} percent`}><span style={{ width: `${memory.confidence * 100}%` }} /></div>}
    </article>
  );
}

function LearningChart({ points }: { points: ReplayPoint[] }) {
  const width = 560;
  const height = 150;
  const maxY = Math.max(1, ...points.map((point) => point.reviewed));
  const coordinate = (index: number, value: number) => ({
    x: points.length <= 1 ? width / 2 : 32 + (index * (width - 56)) / (points.length - 1),
    y: height - 24 - (value / maxY) * (height - 44),
  });
  const on = points.map((_, index) => {
    const previous = points.slice(0, index + 1).filter((entry) => entry.on_caught).length;
    const pointAt = coordinate(index, previous);
    return `${pointAt.x},${pointAt.y}`;
  }).join(" ");
  const off = points.map((_, index) => {
    const previous = points.slice(0, index + 1).filter((entry) => entry.off_caught).length;
    const pointAt = coordinate(index, previous);
    return `${pointAt.x},${pointAt.y}`;
  }).join(" ");
  return (
    <div className="learning-chart">
      <div className="chart-legend"><span><i className="legend-on" />Memory ON · caught</span><span><i className="legend-off" />Memory OFF · caught</span><span><i className="legend-fp" />False positives {points.at(-1)?.on_false_positives ?? 0}</span></div>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Cumulative repeat issues caught with memory on and off">
        <line x1="32" y1={height - 24} x2={width - 24} y2={height - 24} className="chart-axis" />
        <line x1="32" y1="14" x2="32" y2={height - 24} className="chart-axis" />
        <polyline points={off} className="chart-line chart-off" />
        <polyline points={on} className="chart-line chart-on" />
        {points.map((point, index) => {
          const yValue = points.slice(0, index + 1).filter((entry) => entry.on_caught).length;
          const p = coordinate(index, yValue);
          return <circle key={point.reviewed} cx={p.x} cy={p.y} r="3" className="chart-point" />;
        })}
      </svg>
      <div className="chart-axis-label"><span>First PR</span><span>Chronological replay</span><span>Last PR</span></div>
    </div>
  );
}

export default App;
