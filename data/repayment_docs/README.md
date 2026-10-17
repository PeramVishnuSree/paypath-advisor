# Repayment / Aid Policy Corpus (RAG source)

Drop the federal policy documents the assistant retrieves over here, as `.txt` or
`.md` files. The retriever (`src/tools/retriever.py`) indexes everything in this
folder automatically.

## What to add
Official **StudentAid.gov** pages, saved as plain text, covering at least:
- Income-Driven Repayment (IDR) — how payments are calculated, forgiveness timeline
- SAVE plan — income thresholds, status (note: contested / under litigation)
- Public Service Loan Forgiveness (PSLF) — eligibility and requirements
- Standard repayment plan
- Deferment and forbearance
- Loan forgiveness / discharge basics

10–20 short documents is plenty.

## IMPORTANT: pin a snapshot date
Some rules (notably SAVE) change over time. Record the date you downloaded each
page — add it at the top of each file and note the overall snapshot date in the
top-level README. Your evaluation ground truth is only valid as of that date.

## Suggested filenames
Use descriptive names; they appear as citations in answers.
Example: `pslf_eligibility_2026-02.txt`, `idr_overview_2026-02.txt`.
