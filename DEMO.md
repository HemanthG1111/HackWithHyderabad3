# PR Guard demo script

## Three-minute walkthrough

**0:00–0:25 — Start with the PR**

Open the dashboard at `http://localhost:5173`. Point out the repository selector, synthetic PR preset, editable unified diff, and team-memory toggle. Confirm the right rail says **HINDSIGHT LIVE** (not **LOCAL STUB**).

**0:25–1:10 — Show the outage memory blocking a repeat**

Select the checkout timeout or payout idempotency scenario and click **Review pull request**. Explain that deterministic checks identify the changed pattern, Hindsight receives targeted issue summaries, and the finding cites a real memory ID from the recalled set. Expand the provenance card to show its incident/rule type, author, date, and confidence. Point to the inline diff annotation and the server-derived verdict.

**1:10–1:35 — Compare memory off**

Toggle **Team memory** off and rerun the same preset. The detector still runs; only recall is skipped. Compare the finding and verdict, then turn memory back on and rerun to restore the cited team context.

**1:35–2:05 — Show the learning loop**

Accept or dismiss a finding. Explain that the outcome is retained in Hindsight while confidence changes in the local registry. Repeated dismissals of a cited rule surface a retirement proposal; submitting the proposal records it for human review but leaves the rule active.

**2:05–2:35 — Teach, supersede, and reflect**

In the memory rail, teach a team rule with an author and module. To demonstrate supersession, choose the older timeout rule in the supersedes selector before submitting a replacement. Run **Reflect** and show its source IDs; use **Propose rule** to place its synthesis into the reviewable teach form.

**2:35–3:00 — Prove it, then reset**

Run **Run eval** to show the live memory-on/off table, then run **Replay 30 days** if time permits. Finish with **Reset demo**: it resets local feedback state, not retained Hindsight source memories. The reported evaluation values are fixture-run output, not hardcoded dashboard claims.

## Exact 60-second live click path

1. Open `http://localhost:5173`; verify **HINDSIGHT LIVE** in the header.
2. In **Load a scenario**, choose the timeout regression preset.
3. Click **Review pull request**.
4. Expand the finding's **TEAM MEMORY THAT GROUNDED THIS** provenance card and read the author/date and incident evidence.
5. Click **Apply patch** to show the unified-diff preview; do not apply it to a branch.
6. Click **Accept** and point out the confidence/feedback confirmation.
7. Click **Run eval** and show the measured ON/OFF rows. If the flow needs another attempt, use **Reset demo**; it preserves Hindsight history.
