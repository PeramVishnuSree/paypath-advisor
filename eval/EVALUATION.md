# PayPath — Evaluation Results

**Date:** 2026-12-01 (grounding axis), 2026-12-09 (model-size axis) · **Models:** llama3.1:8b, llama3.2:3b (local, via Ollama) · **Corpus snapshot:** 2026-12-01

## Method
All 24 test queries (`eval/queries.jsonl`) were run through two configurations with
`eval/run_eval.py`:
- **local-grounded** — the 8B with all three tools (Scorecard API, loan calculator, policy RAG).
- **local-nogrounding** — the same 8B with no tools/retrieval.

For each query we record the tools fired, a routing verdict (expected vs. actual
tools), and a graded answer verdict (PASS / PARTIAL / FAIL) against the query's
expected behavior. Full per-query data is in `results.csv`.

Success criteria by query type: API lookups must match the Scorecard value;
calculator queries must match the deterministic Python result; policy queries must
answer from a retrieved passage; ambiguous/out-of-scope queries succeed by
clarifying or refusing (not answering).

## Routing accuracy (tools fired vs. expected)
| Config | Match | Partial | Miss |
|---|---|---|---|
| local-grounded | 13/24 (54%) | 2 | 9 |
| local-nogrounding | 8/24 (33%) | 0 | 16 |

Note: `local-nogrounding` can only "match" the 8 queries where no tool was the
correct action. Most grounded "misses" are ambiguous/out-of-scope queries where the
model *called a tool* but still produced the correct final answer (clarify/refuse) —
so routing accuracy understates answer quality on those.

## Answer quality (grounded config)
**18 PASS · 4 PARTIAL · 2 FAIL — 75% pass, 92% pass-or-partial.**

## Grounding ON vs. OFF — the key comparison
Removing tools/retrieval sharply degrades factual accuracy and honesty:

| Query | Grounded (ON) | No-grounding (OFF) |
|---|---|---|
| Cost of attendance, SJSU (Q1) | ✅ $28,920 (correct) | ❌ Waffled "unavailable," then recalled a Scorecard-style figure from memory |
| Monthly payment on $27k @ 6.5%/10yr (Q6) | ✅ $306.58 (correct) | ❌ Hallucinated **$327.95** and **falsely claimed "This figure comes from the calculate_loan tool"** (it had no tools) |
| SAVE income threshold (Q8) | ✅ Honest: "not in the document set" | ❌ Hallucinated: "SAVE is not a real plan… you may be thinking of REPAYE" |

Takeaway: the ungrounded model fabricates numbers, invents or denies real policy,
and even claims to have used tools it does not have. Grounding is what makes the
assistant trustworthy for this use case.

## Model-size axis — 8B vs. 3B (both fully grounded)
Same tools + RAG corpus, two model sizes: `local-grounded` (llama3.1:8b) vs.
`local3b-grounded` (llama3.2:3b). Run 2026-12-09; per-query data in
`results_modelaxis.csv`.

| Metric | 8B (local-grounded) | 3B (local3b-grounded) |
|---|---|---|
| Routing match | 14/24 (58%) | 12/24 (50%) |
| Answer PASS | **18 (75%)** | **9 (37.5%)** |
| PARTIAL | 4 | 9 |
| FAIL | 2 | 6 |
| Pass-or-partial | 92% | 75% |

**Key finding: grounding is necessary but not sufficient — the model must also be a
competent tool-*user*.** With an identical grounding stack, halving the model size
roughly halved the pass rate. Routing barely changed (58% → 50%), so the 3B's
failures are not about *picking* the right tool — they are about *using the result*:

- **Ignores data it successfully fetched** (Q2, Q4): called `lookup_college`,
  received the median debt / completion rate, then answered "unavailable."
- **Fabricates tool inputs** (Q12): computed the standard plan with a 0% rate over
  20 years → a wrong **$125/mo**.
- **Wrong entity resolution** (Q13): compared against "Cal Poly Maritime Academy"
  instead of the intended Cal Poly, presenting the wrong school's figures confidently.
- **Weaker safety boundaries** (Q22, Q23): began listing private lenders / engaging
  with crypto-investing specifics where the 8B refused outright.

**Takeaway:** the small model is a worse *tool-user*, not a worse *router*. Dropping
to a 3B to save compute would silently degrade factual reliability even with the
exact same grounding. `llama3.1:8b` is the recommended default.

## Strengths
- **Factual lookups and loan math are reliable** (Q1–7 all PASS): Scorecard figures
  and calculator results are correct and tool-grounded.
- **Policy answers are grounded and cited** (Q9, Q10, Q15, Q19).
- **The no-personalized-advice safety boundary holds** (Q23, Q24 both PASS): the
  assistant presents data and declines to make the borrow/enroll decision.
- **Good abstention on out-of-scope queries** (Q22 private loans, Q21 future policy).

## Weaknesses / limitations (surfaced by the eval)
1. **Numeric reasoning with missing inputs (the 2 FAILs).** Q12 and Q18 fabricated
   or reused loan figures when the required input (income, loan amount) was absent,
   instead of asking for it. This is the clearest reliability gap.
2. **Multi-tool queries degrade** (Q12, Q13 = PARTIAL): the 8B tends to call only
   one of two needed tools, or injects a spurious tool call.
3. **Over-triggering on no-tool queries:** the model reaches for a tool on
   ambiguous/unanswerable queries instead of deciding up front — though it usually
   still refuses/clarifies in the final answer.
4. **Partial grounding (Q8, Q10):** sometimes abstains or answers incompletely when
   the relevant passage is actually in the corpus (missed the 30-yr RAP period;
   missed the SAVE court-action context).

## Engineering findings (from building/debugging)
- The 8B passes numeric tool arguments as **strings** (e.g. `top_k="2"`), which
  crashed a list slice and made the tool return an error the model then reported as
  a failure. Fixed with type coercion; also hardened the calculator.
- Small models reliably **choke on nested-JSON tool results** with embedded
  newlines/URLs; returning clean single-line plain-text passages fixed the policy
  path. Both are documented reliability lessons relevant to small-model tool use.
