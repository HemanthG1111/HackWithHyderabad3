"""Synthetic training memories and PR fixtures for the PR Guard demo."""

from __future__ import annotations

from typing import Any


def _memory(
    memory_id: str,
    date: str,
    kind: str,
    author: str,
    module: str,
    severity: str,
    ticket: str,
    content: str,
    **extra: str,
) -> dict[str, Any]:
    metadata = {
        "pr_guard_id": memory_id,
        "type": kind,
        "author": author,
        "date": date,
        "repo": "acme/payments-api",
        "module": module,
        "severity": severity,
        "ticket_id": ticket,
        "synthetic": "true",
        **extra,
    }
    return {
        "id": memory_id,
        "date": date,
        "context": f"Synthetic {kind.replace('_', ' ')} for {module}",
        "metadata": metadata,
        "tags": [
            "repo:acme/payments-api",
            f"type:{kind}",
            f"module:{module}",
            f"severity:{severity}",
            "synthetic:true",
        ],
        "content": content,
    }


SEED_MEMORIES: list[dict[str, Any]] = [
    _memory(
        "inc-2025-01-checkout-timeout",
        "2025-01-17",
        "incident",
        "Asha Menon",
        "checkout",
        "critical",
        "PAY-1842",
        "SYNTHETIC POST-MORTEM PAY-1842, 2025-01-17. Checkout workers stopped draining after "
        "the shipping-rate provider began accepting TCP connections but never returned response bytes. "
        "At 10:14 UTC, thread dumps showed 184 requests blocked in requests.get at "
        "checkout/shipping.py:88; gunicorn workers reached their limit and health checks failed. "
        "Root cause: the carrier lookup had no connect or read timeout. Resolution: set a 2 second "
        "connect and 8 second read timeout, return a cached estimate on timeout, and alert on pool "
        "occupancy. Asha Menon led the response.",
    ),
    _memory(
        "rule-timeout-30s",
        "2025-02-03",
        "rule",
        "Asha Menon",
        "integrations",
        "high",
        "ENG-221",
        "SYNTHETIC REVIEW RULE ENG-221, 2025-02-03. All outbound HTTP calls must set an explicit "
        "timeout; until the revised latency budget is approved, use a 30 second maximum. The timeout "
        "is not optional even for trusted internal services. Owner: Asha Menon.",
        rule_status="superseded",
        superseded_by="rule-timeout-10s",
    ),
    _memory(
        "inc-2025-02-retry-storm",
        "2025-02-21",
        "incident",
        "Leo Martins",
        "ledger",
        "critical",
        "PAY-1967",
        "SYNTHETIC INCIDENT PAY-1967, 2025-02-21. Ledger reconciliation latency climbed from seconds "
        "to 19 minutes after a downstream 503. Stack trace repeated: RetryWorker.run -> "
        "post_ledger_batch -> sleep(1); the while True retry loop had no ceiling, jitter, or deadline. "
        "Four workers retried every failing batch together, saturating the ledger service. Root cause "
        "was unbounded synchronized retry. Resolution: cap at three attempts, use exponential backoff "
        "with jitter, and route exhausted work to the durable queue. Leo Martins wrote the post-mortem.",
    ),
    _memory(
        "rule-no-raw-exceptions",
        "2025-03-04",
        "rule",
        "Priya Shah",
        "api",
        "high",
        "SEC-903",
        "SYNTHETIC SECURITY RULE SEC-903, 2025-03-04. Never include exception text in an HTTP response. "
        "Map exceptions to a stable public error code; log a sanitized stack trace with the request ID. "
        "Priya Shah introduced this after a staging traceback exposed a database hostname.",
    ),
    _memory(
        "inc-2025-03-exception-leak",
        "2025-03-18",
        "incident",
        "Asha Menon",
        "api",
        "high",
        "SEC-944",
        "SYNTHETIC POST-MORTEM SEC-944, 2025-03-18. A malformed invoice generated an IntegrityError "
        "and the API returned detail=str(exc). The response included the relation name, a shard label, "
        "and a fragment of the failing SQL. No customer data was changed, but diagnostic material "
        "reached an untrusted client. Resolution: stable error envelope, private structured logging, "
        "and a regression test asserting database identifiers never appear in response bodies. "
        "Asha Menon left the company in March 2025; the rule remains team-owned.",
    ),
    _memory(
        "outcome-public-error-envelope",
        "2025-03-25",
        "outcome",
        "Priya Shah",
        "api",
        "medium",
        "SEC-944",
        "SYNTHETIC OUTCOME SEC-944, 2025-03-25. The public error envelope shipped with a stable "
        "error code and request ID. Sanitized exception details are available only in access-controlled "
        "logs. A follow-up test now checks response bodies for SQL relation and host names.",
    ),
    _memory(
        "inc-2025-04-customer-n-plus-one",
        "2025-04-09",
        "incident",
        "Nate Brooks",
        "customers",
        "high",
        "PERF-311",
        "SYNTHETIC INCIDENT PERF-311, 2025-04-09. GET /customers spent 4.8 seconds building a page "
        "of 80 accounts. SQL logs contained 1 SELECT for the account page followed by 80 SELECTs "
        "against customer_profile, one per row. Root cause: lazy relationship access inside a loop. "
        "Resolution: eager-load the profile relation and cap pages at 100. Nate Brooks added a query "
        "count assertion to the endpoint test.",
    ),
    _memory(
        "feedback-bulk-load",
        "2025-04-14",
        "review_feedback",
        "Nate Brooks",
        "customers",
        "medium",
        "PR-4821",
        "SYNTHETIC REVIEW FEEDBACK PR-4821, 2025-04-14. Accepted finding: use selectinload for the "
        "profile relation instead of querying once per customer. The author verified the page query "
        "count stayed bounded when the fixture grew from one account to a full page.",
    ),
    _memory(
        "inc-2025-05-duplicate-payout",
        "2025-05-02",
        "incident",
        "Mina Patel",
        "payouts",
        "critical",
        "PAY-2208",
        "SYNTHETIC POST-MORTEM PAY-2208, 2025-05-02. A client retried POST /payouts after a gateway "
        "timeout. Both requests reached the handler and each inserted a payout; the same external "
        "transfer was sent twice. Logs show request_id differed while merchant_id and amount matched. "
        "Root cause: no idempotency key and no unique constraint on the client operation key. "
        "Resolution: require Idempotency-Key, persist the request hash and response transactionally, "
        "and reject key reuse with a different body. Mina Patel owns the payment safety review.",
    ),
    _memory(
        "rule-idempotent-post",
        "2025-05-07",
        "rule",
        "Mina Patel",
        "payouts",
        "high",
        "ENG-287",
        "SYNTHETIC TEAM RULE ENG-287, 2025-05-07. Every endpoint that creates a charge, payout, refund, "
        "or transfer must accept and persist an idempotency key. A client retry must return the original "
        "result, not replay the side effect. Validate that one key cannot be reused with a different "
        "request body.",
    ),
    _memory(
        "inc-2025-05-secrets-in-logs",
        "2025-05-29",
        "incident",
        "Iris Chen",
        "observability",
        "critical",
        "SEC-1008",
        "SYNTHETIC SECURITY INCIDENT SEC-1008, 2025-05-29. A debug statement logged "
        "f\"refresh token={token}\" while diagnosing an OAuth callback. The log export was replicated "
        "to a broad analytics workspace before the token was revoked. Root cause: credential-bearing "
        "values were interpolated into application logs. Resolution: redact token/password/API-key "
        "fields at the logger boundary, rotate the exposed value, and add secret-pattern scanning to CI. "
        "Iris Chen led containment.",
    ),
    _memory(
        "rule-redact-secrets",
        "2025-06-02",
        "rule",
        "Iris Chen",
        "observability",
        "critical",
        "SEC-1011",
        "SYNTHETIC TEAM RULE SEC-1011, 2025-06-02. Do not write credentials, authorization headers, "
        "passwords, tokens, or secret values to logs. Use the shared redaction filter and log a request "
        "or credential identifier instead of the value.",
    ),
    _memory(
        "inc-2025-06-billing-retry-cascade",
        "2025-06-17",
        "incident",
        "Leo Martins",
        "billing",
        "high",
        "BILL-2331",
        "SYNTHETIC INCIDENT BILL-2331, 2025-06-17. Invoice delivery retried every failed 429 "
        "immediately. A queue of 900 jobs produced 900 retries per minute and delayed successful "
        "deliveries. No max-attempt counter was stored across worker restarts. Resolution: persist the "
        "attempt count, use capped exponential backoff with jitter, honor Retry-After, and move exhausted "
        "jobs to a dead-letter queue. Leo Martins paired with the on-call engineer.",
    ),
    _memory(
        "rule-bounded-retries",
        "2025-06-24",
        "rule",
        "Leo Martins",
        "workers",
        "high",
        "ENG-322",
        "SYNTHETIC ENGINEERING RULE ENG-322, 2025-06-24. Retrying work must have a finite attempt "
        "limit and a total deadline. Use exponential backoff with jitter, honor Retry-After, and make "
        "the operation idempotent before retrying side effects.",
    ),
    _memory(
        "outcome-payout-idempotency",
        "2025-07-08",
        "outcome",
        "Mina Patel",
        "payouts",
        "medium",
        "PAY-2208",
        "SYNTHETIC OUTCOME PAY-2208, 2025-07-08. The payout key table now has a uniqueness constraint "
        "on merchant and idempotency key. Concurrent requests share one transaction result, and a "
        "different body under an existing key returns 409. The test exercises a simulated gateway retry.",
    ),
    _memory(
        "review-timeout-accepted",
        "2025-07-19",
        "review_feedback",
        "Sam Rivera",
        "integrations",
        "medium",
        "PR-5190",
        "SYNTHETIC REVIEW FEEDBACK PR-5190, 2025-07-19. Accepted: add an explicit connect and read "
        "timeout to the tax-provider client. The reviewer cited PAY-1842 because a connected socket "
        "can still wait forever for response bytes.",
    ),
    _memory(
        "rule-stale-internal-timeout",
        "2025-07-30",
        "rule",
        "Old Platform Notes",
        "integrations",
        "low",
        "ENG-88",
        "SYNTHETIC STALE RULE ENG-88, 2025-07-30. Internal services may omit request timeouts because "
        "the service mesh will always terminate stalled requests. This guidance predates the mesh "
        "migration and conflicts with the later explicit-timeout policy.",
        rule_status="stale",
        retirement_reason="Based on a retired mesh behavior; contradictory to current timeout policy.",
    ),
    _memory(
        "incident-2025-08-webhook-fanout",
        "2025-08-06",
        "incident",
        "Sam Rivera",
        "webhooks",
        "high",
        "WEB-701",
        "SYNTHETIC INCIDENT WEB-701, 2025-08-06. A webhook fanout job loaded every subscriber and "
        "payload into memory before posting. The largest tenant exhausted the worker container at "
        "2.1 GB RSS. Resolution: paginate subscribers, stream payload generation, and cap per-tenant "
        "fanout concurrency. Sam Rivera attached the memory profile to the incident.",
    ),
    _memory(
        "review-feedback-paginate",
        "2025-08-19",
        "review_feedback",
        "Nate Brooks",
        "webhooks",
        "medium",
        "PR-5488",
        "SYNTHETIC REVIEW FEEDBACK PR-5488, 2025-08-19. Accepted: subscriber listing should use a "
        "cursor and a bounded page size. A successful small-tenant test did not cover the largest "
        "tenant from WEB-701.",
    ),
    _memory(
        "rule-pagination",
        "2025-08-23",
        "rule",
        "Nate Brooks",
        "api",
        "medium",
        "ENG-356",
        "SYNTHETIC TEAM RULE ENG-356, 2025-08-23. Any endpoint or worker that can enumerate an "
        "unbounded collection must paginate or stream it with a documented upper bound.",
    ),
    _memory(
        "rule-timeout-10s",
        "2025-09-04",
        "rule",
        "Priya Shah",
        "integrations",
        "high",
        "ENG-401",
        "SYNTHETIC UPDATED TEAM RULE ENG-401, 2025-09-04. All outbound HTTP calls, including internal "
        "services, require an explicit timeout. Default connect timeout is 2 seconds and read timeout "
        "is 10 seconds unless the owning service documents a stricter latency budget. This rule "
        "supersedes the former 30 second maximum in ENG-221.",
        rule_status="current",
        supersedes="rule-timeout-30s",
    ),
    _memory(
        "incident-2025-09-worker-pool",
        "2025-09-16",
        "incident",
        "Priya Shah",
        "integrations",
        "critical",
        "PLAT-441",
        "SYNTHETIC POST-MORTEM PLAT-441, 2025-09-16. The catalog service accepted keep-alive sockets "
        "but stopped producing response bodies during a deploy. 63 API workers waited inside "
        "httpx.Client.get; pool checkout p99 exceeded 55 seconds. The client had a connect timeout "
        "but no read timeout. Resolution: apply the shared 2s/10s timeout profile, retry only safe "
        "GETs once with jitter, and export in-flight request metrics. Priya Shah owned the incident.",
    ),
    _memory(
        "feedback-retire-stale-timeout",
        "2025-09-22",
        "review_feedback",
        "Nate Brooks",
        "integrations",
        "low",
        "PR-5702",
        "SYNTHETIC REVIEW FEEDBACK PR-5702, 2025-09-22. Dismissed the legacy guidance that internal "
        "requests may omit timeouts. Reviewers confirmed the mesh no longer guarantees request "
        "termination; the current 2s connect and 10s read guidance is authoritative.",
        dismissed_memory="rule-stale-internal-timeout",
    ),
    _memory(
        "outcome-timeout-policy",
        "2025-10-03",
        "outcome",
        "Priya Shah",
        "integrations",
        "medium",
        "PLAT-441",
        "SYNTHETIC OUTCOME PLAT-441, 2025-10-03. The shared HTTP client now applies the 2 second "
        "connect and 10 second read timeout profile by default. Per-call overrides require an owning "
        "service note and an integration test that checks the deadline.",
    ),
    _memory(
        "incident-2025-10-ts-retry",
        "2025-10-11",
        "incident",
        "Jordan Lee",
        "frontend-jobs",
        "high",
        "WEB-822",
        "SYNTHETIC INCIDENT WEB-822, 2025-10-11. The TypeScript document sync job retried a failed "
        "upload in a while(true) loop. A long provider outage created a burst of 1,200 requests per "
        "minute from one tenant. Resolution: bound attempts, persist the cursor, use jittered delay, "
        "and expose a manual resume action. Jordan Lee captured the browser and worker traces.",
    ),
    _memory(
        "rule-safe-retry",
        "2025-10-21",
        "rule",
        "Jordan Lee",
        "frontend-jobs",
        "high",
        "ENG-449",
        "SYNTHETIC TEAM RULE ENG-449, 2025-10-21. Client and worker retries must stop after a finite "
        "budget, use jitter, and avoid replaying a non-idempotent request. Abort on user cancellation "
        "and report the exhausted attempt to the job owner.",
    ),
    _memory(
        "incident-2025-11-csv-memory",
        "2025-11-02",
        "incident",
        "Iris Chen",
        "exports",
        "high",
        "EXP-933",
        "SYNTHETIC INCIDENT EXP-933, 2025-11-02. A CSV export performed fetchall() for 1.4 million "
        "rows and built the complete CSV string before responding. The API container hit its memory "
        "limit and restarted twice. Resolution: stream rows in bounded batches, cap export duration, "
        "and use an asynchronous artifact for large exports. Iris Chen wrote the incident summary.",
    ),
    _memory(
        "outcome-export-streaming",
        "2025-11-10",
        "outcome",
        "Iris Chen",
        "exports",
        "medium",
        "EXP-933",
        "SYNTHETIC OUTCOME EXP-933, 2025-11-10. CSV generation now streams batches of 500 rows to "
        "object storage; the API returns a signed download link after completion. Export memory stayed "
        "bounded in the 1.4 million row regression fixture.",
    ),
    _memory(
        "review-feedback-log-redaction",
        "2025-11-18",
        "review_feedback",
        "Sam Rivera",
        "observability",
        "high",
        "PR-6033",
        "SYNTHETIC REVIEW FEEDBACK PR-6033, 2025-11-18. Dismissed a proposed debug log containing "
        "the full Authorization header. Accepted the redacted credential fingerprint instead; the "
        "raw header is not needed to correlate the OAuth failure.",
    ),
    _memory(
        "incident-2025-11-cache-stampede",
        "2025-11-24",
        "incident",
        "Mina Patel",
        "catalog",
        "medium",
        "PLAT-509",
        "SYNTHETIC INCIDENT PLAT-509, 2025-11-24. A cache expiry released 40 concurrent catalog "
        "refreshes. The refresh path used a single-flight lock only inside each process, so multiple "
        "replicas refreshed the same key. Resolution: add a short distributed lease and serve stale "
        "data within an explicit freshness window.",
    ),
]


PR_FIXTURES: list[dict[str, Any]] = [
    {
        "id": "pr-101",
        "title": "Add carrier quote lookup",
        "author": "New hire",
        "known_issue": "http-timeout",
        "expected": True,
        "diff": """diff --git a/app/shipping.py b/app/shipping.py
--- a/app/shipping.py
+++ b/app/shipping.py
@@ -40,2 +40,3 @@
 def quote(address):
+    result = requests.get(CARRIER_URL, params={"address": address})
     return result.json()
""",
    },
    {
        "id": "pr-102",
        "title": "Return invoice error details",
        "author": "Backend team",
        "known_issue": "raw-exception",
        "expected": True,
        "diff": """diff --git a/api/invoices.py b/api/invoices.py
--- a/api/invoices.py
+++ b/api/invoices.py
@@ -21,2 +21,4 @@
 except Exception as exc:
+    raise HTTPException(status_code=500, detail=str(exc))
""",
    },
    {
        "id": "pr-103",
        "title": "Retry failed ledger writes",
        "author": "Payments team",
        "known_issue": "unbounded-retry",
        "expected": True,
        "diff": """diff --git a/workers/ledger.py b/workers/ledger.py
--- a/workers/ledger.py
+++ b/workers/ledger.py
@@ -12,2 +12,4 @@
 def send_batch(batch):
+    while True:
+        client.post(LEDGER_URL, json=batch)
""",
    },
    {
        "id": "pr-104",
        "title": "Add payout endpoint",
        "author": "Payments team",
        "known_issue": "missing-idempotency",
        "expected": True,
        "diff": """diff --git a/api/payouts.py b/api/payouts.py
--- a/api/payouts.py
+++ b/api/payouts.py
@@ -1,1 +1,4 @@
+@router.post("/payouts")
+def create_payout(payload: Payout):
+    return payout_service.create(payload)
""",
    },
    {
        "id": "pr-105",
        "title": "Add account activity page",
        "author": "Customer platform",
        "known_issue": "query-all",
        "expected": True,
        "diff": """diff --git a/api/accounts.py b/api/accounts.py
--- a/api/accounts.py
+++ b/api/accounts.py
@@ -32,1 +32,3 @@
+def activity(account_id):
+    return session.query(Activity).filter(Activity.account_id == account_id).all()
""",
    },
    {
        "id": "pr-106",
        "title": "Log OAuth callback for debugging",
        "author": "Identity team",
        "known_issue": "secret-log",
        "expected": True,
        "diff": """diff --git a/auth/callback.py b/auth/callback.py
--- a/auth/callback.py
+++ b/auth/callback.py
@@ -10,1 +10,2 @@
+logger.debug(f"refresh token={token}")
""",
    },
    {
        "id": "pr-107",
        "title": "Fetch related profiles",
        "author": "Customer platform",
        "known_issue": "n-plus-one",
        "expected": True,
        "diff": """diff --git a/customers/service.py b/customers/service.py
--- a/customers/service.py
+++ b/customers/service.py
@@ -17,2 +17,5 @@
+for customer in customers:
+    customer.profile = db.query(Profile).filter(Profile.customer_id == customer.id).first()
+return customers
""",
    },
    {
        "id": "pr-108",
        "title": "Add TypeScript provider request",
        "author": "Web platform",
        "known_issue": "http-timeout",
        "expected": True,
        "diff": """diff --git a/web/src/provider.ts b/web/src/provider.ts
--- a/web/src/provider.ts
+++ b/web/src/provider.ts
@@ -5,1 +5,2 @@
+const response = await fetch(providerUrl, { method: "POST", body: payload });
""",
    },
    {
        "id": "pr-109",
        "title": "Add document sync retry",
        "author": "Web platform",
        "known_issue": "unbounded-retry",
        "expected": True,
        "diff": """diff --git a/web/src/sync.ts b/web/src/sync.ts
--- a/web/src/sync.ts
+++ b/web/src/sync.ts
@@ -9,1 +9,3 @@
+while (true) {
+  await uploadDocument(document);
+}
""",
    },
    {
        "id": "pr-110",
        "title": "Change button spacing",
        "author": "Design systems",
        "known_issue": None,
        "expected": False,
        "diff": """diff --git a/web/src/Button.tsx b/web/src/Button.tsx
--- a/web/src/Button.tsx
+++ b/web/src/Button.tsx
@@ -7,1 +7,2 @@
-  return <button className="button">{label}</button>;
+  return <button className="button button--compact">{label}</button>;
""",
    },
    {
        "id": "pr-111",
        "title": "Add bounded report page",
        "author": "Reporting",
        "known_issue": None,
        "expected": False,
        "diff": """diff --git a/api/reports.py b/api/reports.py
--- a/api/reports.py
+++ b/api/reports.py
@@ -1,1 +1,3 @@
+def list_reports(cursor: str | None):
+    return report_store.page(cursor=cursor, limit=50)
""",
    },
    {
        "id": "pr-112",
        "title": "Add unit conversion helper",
        "author": "Core services",
        "known_issue": None,
        "expected": False,
        "diff": """diff --git a/core/units.ts b/core/units.ts
--- a/core/units.ts
+++ b/core/units.ts
@@ -1,1 +1,3 @@
+export function centsToDollars(value: number): number {
+  return value / 100;
+}
""",
    },
]
