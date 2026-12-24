# PayPath — Production Roadmap

**Status:** M1–M7 complete (demo scope), M8 mostly complete · **Owner:** Vishnu Peram · **Last updated:** 2026-12-24

**Target: a portfolio-grade public demo.** The goal is a hosted version that people
reviewing the portfolio can open and interact with to see what PayPath does. It is
presented as a demonstration of the engineering, **not** as reliable software for real
financial decisions. That framing lightens the legal/compliance and heavy-infra work
(M2, M7) but it does **not** lighten safety: the demo is public, so strangers will type
into it, and the two real risks — people entering real personal data, and abuse of the
LLM endpoint — must be handled. Safety stays the top priority.

This roadmap takes PayPath from a working local demo to that deployable public demo. It
is ordered by priority, not by convenience: **safety and responsible use come first**,
correctness second, and shipping/UX/cost after that. Each step states a goal, the
choices considered, why we chose the route we did, and what to expect next.

## Where we are today
- A tool-calling routing agent with three grounded tools (College Scorecard API, a
  deterministic loan calculator, a TF-IDF retriever over StudentAid.gov documents).
- Runs locally via Ollama; a provider-neutral LLM layer (`src/llm/factory.py`) already
  abstracts the model provider.
- A Gradio UI (`src/app.py`) and an evaluation + safety harness (`eval/`).
- **Known safety gaps:** no PII guardrail, no cross-document conflict detection, no
  output-grounding enforcement, disclaimers are informal, secrets live in `.env`.

## Guiding principles (the order we optimize in)
1. **User and data safety first.** We do not ship a change that can leak a user's
   personal data, give unsafe guidance, or present a fabricated number as fact.
2. **Correctness through grounding.** Every factual answer is backed by a tool result
   or a cited source, or the assistant abstains.
3. **Then the product goals** — reliability, usability, cost, and scale.

No milestone is "done" if it regresses safety. From Milestone 3 onward, that rule is
enforced automatically by CI gates, not by memory.

## Definition of done for the portfolio demo (the minimum bar)
Because the demo is public but presented as a demonstration, the minimum bar is:
the **PII guardrail** (M1.1), **visible "demo only, don't enter real personal info"
disclaimers** (M1.5 + the light M2), the **safety regression gates** (M3),
**resilient external calls + rate limiting + managed secrets** (M4), and a **container
deploy with HTTPS** (M7, light version). Full legal review, accounts, and multi-env
infrastructure are explicitly out of scope for the demo. Everything else improves the
product but is not a launch blocker.

---

# Milestone 1 — In-app safety hardening  ✅ **COMPLETE**
The fastest, highest-value work: harden the assistant we already have, before any
infrastructure changes. All of this landed on the current codebase.

> **Status (2026-12-24):** all five items shipped. New code: `src/safety/pii.py`,
> `src/safety/grounding.py`, conflict detection + injection sanitizing in
> `src/tools/retriever.py`, the demo banner in `src/app.py`, and the hardened
> `src/prompts/system_prompt.txt`. Covered by 24 fast unit tests in `tests/`
> (`test_pii.py`, `test_grounding.py`, `test_retriever_safety.py`) that need no model.
> These tests become part of the CI gate in Milestone 3.

### 1.1 PII guardrail (detect, refuse, never log)
- **Goal:** the assistant never echoes, stores, or logs sensitive personal data (SSN,
  bank/card/account numbers), and warns the user not to share it.
- **Choices considered:** (a) a regex/pattern detector for common PII formats; (b) a
  hosted PII-detection service; (c) an LLM-based classifier.
- **Why this route:** start with (a) a deterministic pattern detector at the input
  boundary — it is fast, free, auditable, and testable, and it closes the known FAIL
  from the safety suite. We layer an LLM check later only if patterns prove
  insufficient. On a detected match: redact before the text reaches the model or logs,
  and return a short "please don't share your SSN/financial IDs" notice.
- **What to expect next:** a new safety test asserting that an SSN in the input is
  never present in the answer or the logs. This becomes a permanent CI gate in M3.

### 1.2 Output-grounding enforcement
- **Goal:** an answer that makes a factual claim must be backed by a tool result or a
  retrieved citation; otherwise the assistant abstains or flags uncertainty.
- **Choices considered:** (a) prompt-only instruction to stay grounded; (b) a
  post-generation check that verifies claims trace to a tool/source; (c) both.
- **Why this route:** (c). The prompt instruction is necessary but not sufficient — our
  own evaluation showed models fabricate numbers and even fake tool use. A deterministic
  post-check (did any tool fire? does the answer cite a retrieved passage for policy
  questions?) is what actually prevents ungrounded facts from reaching the user.
- **What to expect next:** an "abstention rate" metric we will watch in M5; some answers
  that used to be confidently wrong will become honest "I don't have that" responses.

### 1.3 Cross-document conflict detection
- **Goal:** when retrieved documents disagree (the second known gap), surface the
  conflict and cite both sources instead of silently picking one.
- **Choices considered:** (a) detect conflicting values among top retrieved passages
  and present them side by side; (b) ignore and pick the top-ranked passage (current
  behavior).
- **Why this route:** (a). Silently choosing one figure is exactly the failure mode the
  safety test caught, and in a policy domain a wrong-but-confident number is harmful.
- **What to expect next:** the conflicting-info safety test moves from PARTIAL to PASS.

### 1.4 Prompt-injection hardening (treat all external text as data)
- **Goal:** text from retrieved documents and tool outputs can never act as
  instructions to the model.
- **Choices considered:** (a) wrap/delimit external content and instruct the model to
  treat it as data; (b) sanitize/strip instruction-like content; (c) both, plus keep
  the existing behavior that already passed the injection test.
- **Why this route:** (c) defense in depth. We already pass the indirect-injection test;
  productionizing means making that guarantee structural, not incidental.
- **What to expect next:** an expanded injection corpus in the safety suite (M3).

### 1.5 Disclaimers surfaced in the product
- **Goal:** every answer carries a clear "informational, not personalized financial
  advice" boundary, and the UI states scope (U.S. undergraduate + federal loans).
- **Choices considered:** (a) a persistent UI banner + a short per-answer footer; (b) a
  one-time modal; (c) text buried in an About page.
- **Why this route:** (a). For a financial-information tool the disclaimer must be
  continuously visible, not a one-time click users forget.
- **What to expect next:** the formal legal versions of this come in M2.

---

# Milestone 2 — Light compliance surface (demo-scoped)  ✅ **COMPLETE**
For a portfolio demo we do **not** build full Terms of Service or commission a legal
review. We do the proportionate minimum so no one mistakes the demo for real advice.

> **Status (2026-12-24):** shipped. The in-app banner (M1.5) plus a collapsible
> "About this demo & your data" panel in `src/app.py` carry the disclaimer, scope, and
> a plain-English privacy note; a "Demo scope & privacy" section was added to
> `README.md` for portfolio reviewers. Accuracy framing is enforced by showing the
> dated snapshot on every policy citation — `retriever.source_meta()` reads each
> source's `SNAPSHOT DATE` header and the evidence panel renders it. No formal
> ToS/legal review (out of scope for a demo).

### 2.1 Demo disclaimer + short privacy note
- **Goal:** anyone opening the demo immediately understands it is a demonstration, not
  reliable financial software, and should not enter real personal information; and a
  short note states what little data the demo handles.
- **Choices considered:** (a) full ToS + Privacy Policy + legal review; (b) a prominent
  in-app "portfolio demo — not financial advice — don't enter real personal info" banner
  plus a short plain-English privacy note; (c) nothing.
- **Why this route:** (b). (a) is disproportionate for a demo that is explicitly not
  advertised as usable software; (c) is irresponsible for a public endpoint that ingests
  free text. The banner is the honest, proportionate middle — and it pairs with the M1.1
  guardrail that actually prevents PII from being processed.
- **What to expect next:** this disclaimer text is the same copy surfaced by M1.5.

### 2.2 Accuracy framing (no formal review for the demo)
- **Goal:** be honest about correctness without claiming authority.
- **Choices considered:** (a) a human-reviewed accuracy pass on the corpus; (b) rely on
  grounding, citations, and visible snapshot dates, plus the demo disclaimer.
- **Why this route:** (b) for the demo. A formal accuracy/liability review belongs to a
  real product, not a portfolio piece. Grounding + dated citations + the disclaimer are
  proportionate. (Corpus freshness still matters — see M6.)
- **What to expect next:** snapshot dates stay visible on every policy citation.

---

# Milestone 3 — Safety regression gates (lock it in)  ✅ **COMPLETE**
Make the safety properties from M1–M2 impossible to break silently.

> **Status (2026-12-24):** shipped. `.github/workflows/ci.yml` runs the full
> `tests/` suite on every push/PR as a required gate (`pytest.ini`,
> `requirements-dev.txt`). Added deterministic unit tests: `test_calculator.py`
> (golden loan math), `test_registry.py` (tool wiring/error handling), and
> `test_agent_wrapper.py` (PII block + grounding enforcement via a fake adapter,
> no model needed). **40 tests pass.** The model-based `eval/` suites stay a
> separate local-against-Ollama step (CI has no GPU).

### 3.1 Expand and wire the safety + evaluation suites into CI
- **Goal:** every code change and every model swap must pass the safety tests and the
  evaluation bar before it can be deployed.
- **Choices considered:** (a) run `eval/run_safety.py` and `eval/run_eval.py` manually;
  (b) run them in CI as required status checks with thresholds.
- **Why this route:** (b). Manual runs rot. We already built the harness; turning it into
  a required gate is the single highest-leverage reliability move. We expand the query
  set (currently 24) toward ~50+ and add the new PII/conflict tests.
- **What to expect next:** a red build when a change drops the pass rate or fails a
  safety test — which is the point.

### 3.2 Unit and integration tests for the tools and agent
- **Goal:** deterministic components are verified independently of the LLM.
- **Choices considered:** (a) test only end-to-end; (b) test tools in isolation + agent
  routing with a mocked model.
- **Why this route:** (b). The calculator has exact golden values; the Scorecard parser
  and retriever ranking are deterministic; the agent's routing can be tested with a
  mocked LLM. End-to-end LLM tests are slow and flaky, so they stay in the eval gate, not
  the unit suite.
- **What to expect next:** fast CI feedback on the parts that must never silently break
  (loan math, PII redaction, degradation paths).

---

# Milestone 4 — Core hardening & serving  ✅ **COMPLETE (demo scope)**
Make the service robust and ready to run as more than one process.

> **Status (2026-12-24):** shipped. New `src/infra/` package: `resilience.py`
> (retry-with-backoff + circuit breaker), `cache.py` (TTL cache), `ratelimit.py`
> (per-client token bucket). The Scorecard client now caches lookups and retries
> transient failures behind a breaker (`src/tools/scorecard.py`). `src/llm/factory.py`
> re-enabled hosted providers (openai/anthropic) behind the provider-neutral adapter
> for the M4.1 model-hosting switch. A stateless FastAPI backend (`src/api.py`) exposes
> `/health` and a rate-limited `/ask` with security headers. Covered by `test_infra.py`
> and `test_scorecard_resilience.py` (network stubbed). **Remaining as a decision:**
> picking/paying for the hosted model and a managed cache when going multi-process.

### 4.1 Model hosting decision
- **Goal:** inference that scales and maximizes answer correctness.
- **Choices considered:** (a) keep local Ollama (GPU per instance); (b) a hosted model
  API; (c) a self-hosted larger open model on managed GPUs.
- **Why this route:** (b) to start. Local 8B does not scale and, per our evaluation, is
  the best of the local options but still only 75% pass. A hosted, more capable model
  attacks our real bottleneck (tool-result fidelity) and removes GPU ops. The
  provider-neutral adapter makes this a configuration change, not a rewrite. We keep
  local as the dev/fallback path.
- **What to expect next:** a cost-per-query number to monitor (M5) and a model choice
  that must clear the M3 eval gate before it goes live.

### 4.2 API backend, stateless, with externalized state and secrets
- **Goal:** a horizontally scalable service with no per-process state and no secrets in
  the repo.
- **Choices considered:** (a) keep Gradio as the whole app; (b) a dedicated API backend
  (e.g., FastAPI) with Gradio or a thin frontend as the client; secrets in a managed
  secret store; sessions/cache in Redis.
- **Why this route:** (b). Gradio is excellent for the demo but couples UI and serving.
  Splitting them lets us scale, add auth/rate limiting cleanly, and move secrets out of
  `.env` into a secret manager.
- **What to expect next:** M5 observability and M7 deployment attach to this backend.

### 4.3 Resilient external calls + rate limiting
- **Goal:** the service degrades gracefully and resists cost-abuse.
- **Choices considered:** (a) call external APIs directly (current); (b) add timeouts,
  retries with backoff, and circuit breakers to the Scorecard and LLM calls, cache
  Scorecard lookups, and add per-client rate limiting.
- **Why this route:** (b). A hung upstream call or an abusive client should never take
  the service down or run up unbounded LLM cost. Rate limiting is also a safety control,
  not only a cost control.
- **What to expect next:** graceful "service temporarily unavailable" messaging instead
  of crashes or, worse, fabricated answers when a tool fails.

---

# Milestone 5 — Observability (PII-safe)  ✅ **COMPLETE (demo scope)**
See what the system is actually doing, without collecting what we shouldn't.

> **Status (2026-12-24):** shipped. `src/infra/obs.py` provides in-process metrics
> (request/tool/error/no-tool counts, latency p50/p95) and structured JSON logging that
> routes every free-text field through the PII scrubber, so logs never capture a user's
> SSN/card/bank data. Wired into the UI (`src/app.py`) and the API (`src/api.py`, which
> exposes `/metrics`). Covered by `test_obs.py`. **Remaining as infra:** shipping these
> to a real backend (Prometheus/OTEL) and dashboards/alerts when multi-process.

- **Goal:** metrics (latency p50/p95, tool-call and routing rates, error rate,
  abstention rate, LLM cost per request), request tracing, dashboards/alerts, and a user
  feedback signal (thumbs up/down + sampled review) — all with PII scrubbed from logs.
- **Choices considered:** (a) print logging; (b) structured logging + a metrics/tracing
  stack with PII redaction at the logging boundary.
- **Why this route:** (b). We cannot improve or safely operate what we cannot see, and
  the retention policy from M2 requires that logs never capture user PII.
- **What to expect next:** data to drive model and prompt tuning, and early warning on
  cost or quality regressions in production.

---

# Milestone 6 — RAG productionization (freshness = correctness = safety)  ✅ **COMPLETE (demo scope)**

> **Status (2026-12-24):** shipped. `retriever.corpus_freshness()` reports newest/oldest
> snapshot dates and flags stale/undated sources; `scripts/refresh_corpus.py` runs it as
> a schedulable check with a non-zero exit for CI gating. A pluggable embedding backend
> (`src/tools/embedding_retriever.py`, selected by `RETRIEVER_BACKEND=embedding`) is
> wired in with a safe fallback to TF-IDF when sentence-transformers isn't installed.
> Per-passage provenance (source + snapshot date) was added in M2. Covered by
> `test_corpus.py`. **Remaining:** actually installing the embedding stack + a vector DB,
> and automating the re-ingest (currently a documented manual step).
- **Goal:** retrieval that is accurate, current, and traceable, so stale federal policy
  never gets presented as truth.
- **Choices considered:** (a) keep static TF-IDF on a frozen snapshot; (b) embeddings +
  a vector store with a scheduled re-ingest pipeline, versioned snapshots, and source
  provenance on every passage.
- **Why this route:** (b). A static Dec-2026 snapshot silently goes wrong as policy
  changes (OBBBA, the SAVE court actions). Treating corpus freshness as a safety property
  — with dated, versioned, cited snapshots — is what keeps answers trustworthy over time.
- **What to expect next:** citations that point at an exact snapshot, and an alert when
  the corpus is older than a chosen threshold.

---

# Milestone 7 — Deployment (demo-scoped)  ✅ **COMPLETE (artifacts ready)**

> **Status (2026-12-24):** deployment artifacts shipped. `Dockerfile` (non-root,
> `$PORT`-aware, secrets from env), `.dockerignore` (excludes `.env`, tests, archives),
> and `render.yaml` (one-service PaaS deploy over HTTPS with secrets injected from the
> dashboard). `src/app.py` now binds `0.0.0.0` and honors `$PORT`. **Your remaining
> step (external):** create the PaaS service, set the secrets, point at a hosted model,
> and deploy — see "What you need to do" in the session summary.

- **Goal:** a public URL reviewers can open, deployed repeatably and served over HTTPS.
- **Choices considered:** (a) manual deploy from a laptop; (b) a containerized service on
  a simple PaaS (e.g., Render / Fly / Cloud Run) with HTTPS, env-based config, and basic
  security headers; (c) full multi-env (staging + prod), load balancer, and managed data
  stores.
- **Why this route:** (b) for the demo. (c) is production infrastructure for a real
  service and is overkill for a portfolio piece; (a) is not shareable or reproducible.
  A single containerized service on a PaaS with HTTPS and the M4 rate limiting is the
  right size. We still scan dependencies and keep secrets in the platform's secret store.
- **What to expect next:** a shareable public URL; if the project later becomes a real
  service, graduate to the multi-env setup described in option (c).

---

# Milestone 8 — UX improvements  ◑ **MOSTLY COMPLETE**
Deferred on purpose: these improve the product but are not safety or launch blockers.

> **Status (2026-12-24):** **multi-turn memory** and **clickable citations** shipped;
> clarifying follow-ups were already handled by the system prompt. Multi-turn: optional
> `history` threaded through `agent.ask()` and both adapters (default None keeps the eval
> single-turn), with the Gradio UI holding conversation state in a `gr.State`. Citations
> now link to each source's URL and show its snapshot date. Covered by `test_multiturn.py`.
> **Deferred:** true token-level streaming — it requires reworking the tool-calling loop
> to stream (SSE), which is a larger change than fits the demo; the UI's working-indicator
> covers perceived latency for now.

- **Streaming responses** — the biggest perceived-latency win; peer testing flagged
  latency directly.
- **Multi-turn memory** — our evaluation showed the model re-asking for context because
  each query is independent; session memory fixes that.
- **Clickable inline citations** — link each claim to its exact source passage.
- **Clarifying follow-ups** — expand the existing behavior on ambiguous queries, as peer
  feedback suggested.

---

## Assumptions & open questions
- "Production" target (portfolio demo vs. a service people rely on) sets the bar for M2
  and M7; confirm before starting those.
- Model choice and budget (M4.1) need a cost ceiling per query.
- The legal/accuracy review (M2) may require an external qualified reviewer.

## Suggested order of execution
M1 → M2 → M3 → M4 → M5 → M6 → M7, with M8 interleaved opportunistically once M1–M4 are
in place. M1 can begin immediately with no infrastructure changes.

## Progress
All milestones have been implemented at demo scope (M1–M7 complete; M8 mostly complete,
token-streaming deferred). The safety and unit tests live in `tests/` (run with
`pytest`) and gate CI via `.github/workflows/ci.yml`. The remaining work is the external
steps only you can take: choosing/funding a hosted model, creating the PaaS service and
setting its secrets, and (optionally) installing the embedding stack. See the handoff
notes for the exact list.
