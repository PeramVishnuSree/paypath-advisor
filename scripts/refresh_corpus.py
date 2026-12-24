"""Corpus freshness check + re-ingest reminder (roadmap M6).

Federal policy changes (OBBBA, SAVE court actions) silently invalidate a static
snapshot, so stale retrieval is a safety problem, not just a quality one. Run this
on a schedule (cron / CI) and alert when any policy snapshot is older than the
threshold.

Usage:
    python scripts/refresh_corpus.py            # report freshness
    python scripts/refresh_corpus.py --max-age 90

Exit code is non-zero when stale or undated sources are found, so it can gate CI.

Re-ingest (manual for the demo): re-download the StudentAid.gov pages listed under
each file's SOURCE header, update the body and the SNAPSHOT DATE, and keep the old
version in git history for provenance. The embedding index (RETRIEVER_BACKEND=
embedding) rebuilds automatically on next start.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import config  # noqa: E402
from src.tools import retriever  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=int, default=config.CORPUS_MAX_AGE_DAYS,
                    help="max snapshot age in days before a source is 'stale'")
    args = ap.parse_args()

    report = retriever.corpus_freshness(max_age_days=args.max_age)
    print(f"Corpus freshness as of {report['as_of']} "
          f"(threshold {report['max_age_days']} days)")
    print(f"  newest snapshot: {report['newest']}")
    print(f"  oldest snapshot: {report['oldest']}")
    print(f"  stale sources ({len(report['stale'])}): "
          f"{', '.join(report['stale']) or 'none'}")
    if report["undated"]:
        print(f"  UNDATED sources ({len(report['undated'])}): "
              f"{', '.join(report['undated'])}")

    problems = report["stale"] or report["undated"]
    if problems:
        print("\n⚠️  Action needed: re-ingest the sources above (see this file's header).")
        return 1
    print("\n✅ Corpus is within the freshness threshold.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
