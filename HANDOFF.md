# PR Guard handoff

## Current state

PR Guard is implemented as a FastAPI service and React/Vite dashboard. The source includes the Hindsight Cloud adapter, per-repository bank mapping, Groq review with deterministic fallback, citation grounding, confidence/supersession state, history import, reflection, replay, and evaluation.

The seed corpus contains thirty synthetic memories and twelve Python/TypeScript pull-request fixtures. `README.md` documents setup, architecture, verified Hindsight calls, evaluation methodology/results, and limitations. `DEMO.md` has the three-minute walkthrough and exact 60-second click path.

## Verification completed

- Python suite: 16 tests passed.
- Frontend production build: `npm run build` passed.
- Live Hindsight evaluation of twelve fixtures: memory ON precision 100.0%, recurring-issue recall 100.0%, cited incident recall 55.6%, citation grounding 100.0%; memory OFF precision 100.0%, recurring-issue recall 100.0%, cited incident recall 0.0%, grounding N/A. These are fixture measurements, not production estimates.
- Hindsight SDK pinned to `hindsight-client==1.3.2`; client, retain, recall, and reflect shapes were verified. A prior live adapter smoke measured 2,000.5 ms synchronous retain completion and 693.9 ms recall.
- Groq requests for both configured models received HTTP 403 in the execution environment. The deterministic fallback works; live function-calling remains unverified.

## Resume checklist

1. Run `python -m pytest -q` and `npm run build` after further changes.
2. Confirm whether the live 25-event replay completed. It was started against a new Hindsight bank, but its final stream result was not collected before pausing. If needed, rerun **Replay 30 days** from the dashboard or call the replay stream again.
3. If Groq access is available, run a live review and verify tool-call parsing; never print or commit credentials.
4. Review the Git status and `.gitignore` before staging. `.env`, `.data`, `.venv`, build output, and editor settings must remain untracked.
5. Continue from `README.md` and `DEMO.md`; do not present new benchmark numbers without rerunning `python -m backend.eval`.

The workspace originally had no Git metadata. The remote repository requested for publication is `https://github.com/HemanthG1111/HackWithHyderabad3.git`.
