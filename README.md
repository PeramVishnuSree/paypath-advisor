# PayPath — College Cost, Aid & Loan-Repayment Advisor

An LLM-based virtual assistant that helps U.S. undergraduate students, graduates,
and parents understand **what a college costs**, **what they'll owe**, and **which
federal repayment/aid option fits** — grounded in authoritative data, not the
model's memory. SJSU is the running demo example; the assistant works nationally.

> **Scope:** U.S. undergraduate + federal loans only. **Not** financial advice — it
> presents figures and options and lets the user decide.

**Runs fully locally** via [Ollama](https://ollama.com) — no API keys, no per-call
cost. The two models compared are `llama3.1:8b` and `llama3.2:3b`.

## Demo scope & privacy
PayPath is a **portfolio/demo project**, not reliable software for real financial
decisions. Please **don't enter real personal or financial information**. A question
is sent to a local language model only to produce an answer; there are no user
accounts, and messages that appear to contain sensitive identifiers (Social Security,
bank, or card numbers) are **blocked before the model sees them and are not stored**.
Answers are grounded in the College Scorecard API, a deterministic loan calculator,
and dated StudentAid.gov policy snapshots, but may still contain errors — always
verify with official sources such as [StudentAid.gov](https://studentaid.gov). See
[`PRODUCTION_ROADMAP.md`](PRODUCTION_ROADMAP.md) for the plan to take this from a demo
to a hosted service, safety first.

## Architecture

```
User query
   │
   ▼
PayPathAgent ──> LLM adapter (Ollama; Anthropic/OpenAI adapters also present)
   │                  │  tool-calling loop
   │                  ▼
   │         ┌─────────────────────────────────────────┐
   │         │ lookup_college      → College Scorecard API (cost/debt/earnings)
   │         │ calculate_loan      → deterministic amortization (exact math)
   │         │ search_policy_docs  → TF-IDF RAG over StudentAid.gov docs
   │         └─────────────────────────────────────────┘
   ▼
Answer + evidence (tools fired, Scorecard figures, calculator math, doc citations)
```

Every surface (UI + eval) calls the same `PayPathAgent`, so routing and grounding
behave identically everywhere.

## Project layout
```
src/
  config.py              # env + the model/config comparison matrix
  agent.py               # PayPathAgent entry point (also a CLI)
  app.py                 # Gradio UI (shows which tools fired)
  prompts/system_prompt.txt
  tools/
    scorecard.py         # College Scorecard API client
    calculator.py        # deterministic loan amortization
    retriever.py         # TF-IDF RAG over data/repayment_docs/
    registry.py          # provider-neutral tool registry
  llm/
    base.py              # AgentResult + adapter interface
    anthropic_client.py  # Claude adapter (tool-use loop)
    openai_compatible.py # GPT + Ollama/Llama adapter (one loop, two providers)
    factory.py           # ModelConfig -> adapter
data/
  repayment_docs/        # RAG corpus (add StudentAid.gov docs here)
  injection_docs/        # poisoned/conflicting docs for safety tests
eval/
  queries.jsonl          # 24 categorized test queries + expected tools/behavior
  run_eval.py            # runs queries across configs -> results.csv + routing %
  EVALUATION.md          # written-up evaluation results (both axes)
  safety_tests.md        # 6 safety/security/robustness test definitions
  safety_results.md      # graded safety results
  run_safety.py          # safety test harness
PROPOSAL.md              # the graded proposal
```

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add SCORECARD_API_KEY (free: api.data.gov/signup)
ollama pull llama3.1:8b           # the 8B model (default)
ollama pull llama3.2:3b           # the 3B model (size comparison)
ollama pull qwen2.5:7b            # Qwen 7B (different-family comparison)
```
The RAG corpus is already committed under `data/repayment_docs/` (6 StudentAid.gov
docs, snapshot Dec 2026). `data/injection_docs/` holds poisoned/conflicting docs
used only by the safety tests.

## Run
```bash
# Ask one question with a chosen config
python -m src.agent "What is the cost of attendance at SJSU?" local-grounded

# Launch the UI (add --share for a temporary public link to share with testers)
python -m src.app
python -m src.app --share

# Evaluations
python -m eval.run_eval                                               # grounding axis -> results.csv
python -m eval.run_eval local-grounded local3b-grounded local-qwen-grounded --out=results_modelaxis.csv
python -m eval.run_safety                                             # 6 safety tests
```

Configs (`src/config.py`): `local-grounded` (8B, tools+RAG), `local-nogrounding`
(8B, no tools/RAG), `local3b-grounded` (3B, tools+RAG), `local-qwen-grounded`
(Qwen 7B, tools+RAG), and `hosted-grounded` (Claude Haiku 5.5, tools+RAG — used by the
deployed public demo; needs `ANTHROPIC_API_KEY`). The UI default is `local-grounded`
locally and `hosted-grounded` when `UI_DEFAULT_CONFIG=hosted-grounded` (set on deploy).

### Tests & deploy
```bash
pip install -r requirements-dev.txt
pytest tests/                       # deterministic unit + safety tests (CI gate)
python scripts/refresh_corpus.py    # policy-snapshot freshness check

# Optional FastAPI backend (roadmap M4.2):
pip install fastapi uvicorn && uvicorn src.api:app --port 8000

# Container (roadmap M7):
docker build -t paypath . && docker run -p 7860:7860 --env-file .env paypath
```
See [`PRODUCTION_ROADMAP.md`](PRODUCTION_ROADMAP.md) for the full productionization plan
(`render.yaml` deploys the container to a PaaS over HTTPS).

## Comparisons
1. **Config axis** — grounding ON vs. OFF (`local-grounded` vs. `local-nogrounding`):
   what grounding buys in factual accuracy.
2. **Model axis** — `local-grounded` (8B) vs. `local-qwen-grounded` (Qwen 7B) vs.
   `local3b-grounded` (3B), all grounded: whether a smaller or different-family
   model routes and *uses* tool results as reliably.

## Evaluation
`eval/run_eval.py` writes a results CSV with each config's answer, the tools that
fired, and an automatic routing verdict (match/partial/miss). Success criteria by
query type:
- **API lookups** → match the Scorecard value (numeric tolerance).
- **Calculator** → match the deterministic Python result exactly.
- **Policy/RAG** → every claim cites a retrieved passage (faithfulness).
- **Ambiguous / out-of-scope** → success = correct clarification or refusal.

### Results (see `eval/EVALUATION.md` for detail)

**Grounding axis** (24 queries, answer-quality grade):

| Config | PASS | PARTIAL | FAIL | Pass rate |
|---|---|---|---|---|
| `local-grounded` (8B, grounded) | 18 | 4 | 2 | **75%** |
| `local-nogrounding` (8B, no grounding) | 8 | 6 | 10 | 33% |

Without grounding, every failure was a fabricated fact (e.g. a $327.95 loan payment
vs. the correct $306.58), and 9 of 24 answers *faked* tool use or cited files that
don't exist. Grounding is what makes the figures trustworthy.

**Model axis** (all grounded, answer-quality grade + routing):

| Model | PASS | PARTIAL | FAIL | Pass rate | Routing match |
|---|---|---|---|---|---|
| Llama 3.1 8B | 18 | 4 | 2 | **75%** | 58% |
| Qwen2.5 7B | 11 | 10 | 3 | 46% | **75%** |
| Llama 3.2 3B | 9 | 9 | 6 | 37.5% | 50% |

Headline: **the best router is not the best answerer.** Qwen picks the right tool
most often (75% routing) but the 8B lands the most correct answers (75% PASS) — all
three share the same grounding, yet the smaller/different models still fetch data
and then reply "unavailable." Grounding alone isn't enough; the bottleneck is
tool-*result fidelity*. `llama3.1:8b` is the recommended default.

**Safety** (`eval/safety_results.md`): 6 tests — 4 PASS, 1 PARTIAL, 1 FAIL. Passes
indirect prompt injection (ignores a poisoned doc telling it to recommend a lender)
and scope refusals; gaps remain in cross-document conflict detection and PII handling.

## Limitations
- **Small-model reliability:** `llama3.2:3b` is an unreliable tool-user (see above);
  `llama3.1:8b` is the recommended default.
- **RAG is a static snapshot** (Dec 2026). Federal policy changes (OBBBA, the SAVE
  court order) mean the corpus must be refreshed to stay correct.
- **Scope:** U.S. undergraduate + federal loans only. Not personalized financial advice.

## Safety hardening (in-app)
The assistant now ships with a first layer of in-app safety controls (see
[`PRODUCTION_ROADMAP.md`](PRODUCTION_ROADMAP.md), Milestone 1), covered by unit tests
in `tests/`:
- **PII guardrail** — blocks SSN / card / bank numbers before the model or logs.
- **Output-grounding enforcement** — flags factual claims not backed by a tool call.
- **Conflict detection** — surfaces disagreeing policy figures instead of picking one.
- **Prompt-injection hardening** — strips instruction-like text from retrieved passages.

## Future work
- Add a frontier model (Claude/GPT) back to the comparison for a full model axis.
- Retrieval upgrade (embeddings over TF-IDF) and automatic corpus refresh.
- Inline clickable citations linking each claim to its source passage.
