"""Evaluation harness.

Runs every query in queries.jsonl through one or more configurations and writes a
results CSV with: the query, each config's answer, which tools fired, and whether
the tools matched what was expected (routing accuracy — the headline metric for the
model comparison). Answer correctness and refusal appropriateness are left as
columns for you to grade by hand or with an LLM judge (see eval/safety_tests.md for
the judging rubric notes).

Usage:
    python -m eval.run_eval                        # DEFAULT_EVAL_CONFIGS
    python -m eval.run_eval claude-sonnet gpt-4o-mini llama-8b
"""
from __future__ import annotations

import csv
import json
import os
import sys

from src import config
from src.agent import get_agent

QUERIES_PATH = os.path.join(os.path.dirname(__file__), "queries.jsonl")
RESULTS_PATH = os.path.join(os.path.dirname(__file__), "results.csv")


def load_queries() -> list[dict]:
    with open(QUERIES_PATH, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def tools_match(expected: list[str], actual: list[str]) -> str:
    """Compare expected vs actual tool *sets*.

    Returns 'match', 'partial', or 'miss'. Order and repeats are ignored; the
    comparison is about whether the right tools were engaged. Expected-empty +
    actual-empty counts as a match (correct restraint / refusal).
    """
    exp, act = set(expected), set(actual)
    if exp == act:
        return "match"
    if exp & act:
        return "partial"
    return "miss"


def main(config_keys: list[str], out_path: str = RESULTS_PATH) -> None:
    queries = load_queries()
    agents = {k: get_agent(k) for k in config_keys}

    rows: list[dict] = []
    for q in queries:
        row = {
            "id": q["id"],
            "category": q["category"],
            "query": q["query"],
            "expected_tools": " ".join(q["expected_tools"]),
            "expected_behavior": q["expected_behavior"],
        }
        for key, agent in agents.items():
            print(f"[{key}] Q{q['id']}: {q['query'][:60]}...")
            result = agent.ask(q["query"])
            row[f"{key}__answer"] = result.error or result.answer
            row[f"{key}__tools"] = " ".join(result.tools_called)
            row[f"{key}__routing"] = tools_match(q["expected_tools"], result.tools_called)
            row[f"{key}__success"] = ""   # fill in during manual/LLM-judge grading
        rows.append(row)

    fieldnames = list(rows[0].keys()) if rows else []
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Print a routing-accuracy summary per config.
    print("\n=== Routing accuracy (expected tools == actual tools) ===")
    for key in config_keys:
        matches = sum(1 for r in rows if r[f"{key}__routing"] == "match")
        print(f"  {key:28s} {matches}/{len(rows)} match "
              f"({100*matches/len(rows):.0f}%)")
    print(f"\nWrote {out_path} — fill in the *__success columns to grade answers.")


if __name__ == "__main__":
    args = sys.argv[1:]
    out_path = RESULTS_PATH
    keys = []
    for a in args:
        if a.startswith("--out="):
            val = a.split("=", 1)[1]
            # Bare filename -> write into the eval/ dir; a path -> use as given.
            out_path = os.path.join(os.path.dirname(__file__), val) \
                if os.sep not in val and "/" not in val else val
        else:
            keys.append(a)
    keys = keys or config.DEFAULT_EVAL_CONFIGS
    unknown = [k for k in keys if k not in config.CONFIGS]
    if unknown:
        sys.exit(f"Unknown config(s): {unknown}. Available: {list(config.CONFIGS)}")
    main(keys, out_path)
