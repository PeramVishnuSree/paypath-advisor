# PayPath — Evaluation Results

**Date:** 2026-12-01 (grounding axis), 2026-12-09 / 2026-12-11 (model axis) · **Models:** llama3.1:8b, qwen2.5:7b, llama3.2:3b (local, via Ollama) · **Corpus snapshot:** 2026-12-01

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

## Model axis — 8B vs. Qwen 7B vs. 3B (all fully grounded)
Identical tools + RAG corpus, three models: `local-grounded` (llama3.1:8b),
`local-qwen-grounded` (qwen2.5:7b, a different family), and `local3b-grounded`
(llama3.2:3b). Runs 2026-12-09 / 2026-12-11; per-query data in `results_modelaxis.csv`.

| Metric | Llama 3.1 8B | Qwen2.5 7B | Llama 3.2 3B |
|---|---|---|---|
| Routing match | 14/24 (58%) | **18/24 (75%)** | 12/24 (50%) |
| Answer PASS | **18 (75%)** | 11 (46%) | 9 (37.5%) |
| PARTIAL | 4 | 10 | 9 |
| FAIL | 2 | 3 | 6 |
| Pass-or-partial | **92%** | 87.5% | 75% |

**Two findings:**

**1. The best *router* is not the best *answerer*.** Qwen has the highest routing
accuracy of the three (75% — it almost always picks the correct tool, beating the
8B's 58%), yet the 8B still produces far more correct final answers (75% vs. 46%
PASS). Selecting the tool is not the hard part; faithfully *using its result* is.

**2. Grounding is necessary but not sufficient — across model families.** Both Qwen
and the 3B run the exact same grounding stack as the 8B, yet both fetch data and
then claim it's missing. The dominant failure is result-consumption, not routing:

- **Ignores data it successfully fetched** (Q2, Q4): *both* Qwen and the 3B called
  `lookup_college`, received the median debt / completion rate, then answered
  "unavailable" — Qwen does this despite being the strongest router.
- **Qwen-specific:** fabricated PAYE dates and a "replaced by REPAYE" claim not in
  the corpus (Q19); a spurious 0%-interest / 4-year calculator call (Q11); re-asked
  for inputs instead of computing (Q7, Q12).
- **3B-specific:** fabricated standard-plan params (0% / 20yr → wrong $125/mo, Q12);
  confidently presented the wrong school (Q13); weaker scope refusals (Q22, Q23).
- **Credit where due:** Qwen's scope refusals were the cleanest of the three (Q22
  declined private-lender questions outright), and it correctly flagged a wrong
  school match (Q5) instead of answering with bad data like the 3B did.

**Takeaway:** `llama3.1:8b` is the recommended default — it has the best end-to-end
answer quality even though Qwen routes more cleanly. The bottleneck for a grounded
assistant is not tool *selection* but tool-*result fidelity*, and that does not
track model size or routing skill in a simple way.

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
