# PayPath — College Cost, Aid & Loan-Repayment Advisor

An LLM-based virtual assistant that helps U.S. undergraduate students, graduates,
and parents understand **what a college costs**, **what they'll owe**, and **which
federal repayment/aid option fits** — grounded in authoritative data, not the
model's memory. SJSU is the running demo example; the assistant works nationally.

> **Scope:** U.S. undergraduate + federal loans only. **Not** financial advice — it
> presents figures and options and lets the user decide.

## Architecture

```
User query
   │
   ▼
PayPathAgent ──> LLM adapter (Anthropic / OpenAI / Ollama)
   │                  │  tool-calling loop
   │                  ▼
   │         ┌─────────────────────────────────────────┐
   │         │ lookup_college      → College Scorecard API (cost/debt/earnings)
   │         │ calculate_loan      → deterministic amortization (exact math)
   │         │ search_policy_docs  → TF-IDF RAG over StudentAid.gov docs
   │         └─────────────────────────────────────────┘
   ▼
Answer + list of tools that fired  (logged for routing-accuracy metric)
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
  safety_tests.md        # 6 safety/security/robustness tests
PROPOSAL.md              # the graded proposal
```

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # then fill in your keys
```
Get a free College Scorecard key at https://api.data.gov/signup/.
For the local model: install [Ollama](https://ollama.com), then `ollama pull llama3.1:8b`.

Add RAG documents to `data/repayment_docs/` (see that folder's README).

## Run
```bash
# Ask one question with a chosen config
python -m src.agent "What is the cost of attendance at SJSU?" claude-sonnet

# Launch the UI
python -m src.app

# Run the evaluation across configs
python -m eval.run_eval claude-sonnet claude-sonnet-nogrounding gpt-4o-mini
```

## Comparisons (see `src/config.py`)
1. **Model axis** — frontier (Claude Sonnet / GPT-4o) vs. small open (Llama-3.1-8B),
   scored on **tool-routing accuracy** (printed by `run_eval.py`).
2. **Config axis** — grounding ON vs. OFF (`claude-sonnet` vs.
   `claude-sonnet-nogrounding`), to measure hallucinated figures/rules.

## Evaluation
`eval/run_eval.py` writes `results.csv` with each config's answer, the tools that
fired, and an automatic routing verdict (match/partial/miss). Success criteria by
query type:
- **API lookups** → match the Scorecard value (numeric tolerance).
- **Calculator** → match the deterministic Python result exactly.
- **Policy/RAG** → every claim cites a retrieved passage (faithfulness).
- **Ambiguous / out-of-scope** → success = correct clarification or refusal.

## Status
Scaffold complete and runnable. **TODO before submission:** populate
`data/repayment_docs/`, run the eval + safety tests, record peer-testing feedback,
and add inline citations rendering in the UI.
