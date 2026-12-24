"""College Scorecard API client (U.S. Department of Education).

Docs: https://collegescorecard.ed.gov/data/documentation/
Endpoint: https://api.data.gov/ed/collegescorecard/v1/schools
Free API key: https://api.data.gov/signup/

Provides authoritative, checkable ground truth for cost/debt/earnings queries.
If a school is not found or a field is missing, we return a clear "unavailable"
signal so the assistant can decline rather than fabricate a number.
"""
from __future__ import annotations

import requests

from src import config
from src.infra.cache import TTLCache
from src.infra.resilience import CircuitBreaker, CircuitOpenError, retry_call

BASE_URL = "https://api.data.gov/ed/collegescorecard/v1/schools"
REQUEST_TIMEOUT = 20  # seconds, per attempt

# Resilience (roadmap M4.3): cache idempotent lookups, retry transient failures, and
# stop hammering the API when it is consistently down.
_CACHE = TTLCache(ttl_seconds=6 * 3600)
_BREAKER = CircuitBreaker(fail_max=5, reset_after=30.0)

# The Scorecard field names we care about. Keeping this list explicit documents
# exactly what the assistant can ground on.
FIELDS = ",".join(
    [
        "id",
        "school.name",
        "school.city",
        "school.state",
        "latest.cost.attendance.academic_year",      # total cost of attendance
        "latest.cost.avg_net_price.public",
        "latest.cost.avg_net_price.private",
        "latest.aid.median_debt.completers.overall",  # median debt of graduates
        "latest.earnings.10_yrs_after_entry.median",  # median earnings
        "latest.completion.completion_rate_4yr_150nt",
    ]
)


class ScorecardError(RuntimeError):
    """Raised for configuration or API errors worth surfacing to the user."""


def lookup_college(name: str) -> dict:
    """Look up cost/debt/earnings for a college by (partial) name.

    Returns a dict with a `found` flag. When found, numeric fields may still be
    None if Scorecard has no data for that school — the assistant must treat None
    as "unavailable" and say so rather than guess.
    """
    if not config.SCORECARD_API_KEY:
        raise ScorecardError(
            "SCORECARD_API_KEY is not set. Add it to .env "
            "(free key at https://api.data.gov/signup/)."
        )

    cache_key = name.strip().lower()
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached

    params = {
        "api_key": config.SCORECARD_API_KEY,
        "school.name": name,
        "fields": FIELDS,
        "per_page": 5,
        "sort": "latest.student.size:desc",  # prefer the larger matching campus
    }

    def _do_request():
        resp = requests.get(BASE_URL, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return resp

    try:
        resp = _BREAKER.call(
            lambda: retry_call(_do_request, retries=2, backoff=0.5,
                               exceptions=(requests.RequestException,))
        )
    except CircuitOpenError:
        raise ScorecardError(
            "The College Scorecard service is temporarily unavailable. "
            "Please try again in a moment."
        )
    except requests.RequestException as exc:  # network / HTTP error after retries
        raise ScorecardError(f"Scorecard API request failed: {exc}") from exc

    results = resp.json().get("results", [])
    if not results:
        not_found = {"found": False, "query": name}
        _CACHE.set(cache_key, not_found)
        return not_found

    top = results[0]
    net_price = (
        top.get("latest.cost.avg_net_price.public")
        or top.get("latest.cost.avg_net_price.private")
    )
    result = {
        "found": True,
        "name": top.get("school.name"),
        "city": top.get("school.city"),
        "state": top.get("school.state"),
        "annual_cost_of_attendance": top.get("latest.cost.attendance.academic_year"),
        "avg_net_price": net_price,
        "median_debt_graduates": top.get("latest.aid.median_debt.completers.overall"),
        "median_earnings_10yr": top.get("latest.earnings.10_yrs_after_entry.median"),
        "completion_rate_4yr": top.get("latest.completion.completion_rate_4yr_150nt"),
        "other_matches": [r.get("school.name") for r in results[1:]],
    }
    _CACHE.set(cache_key, result)
    return result


SCORECARD_TOOL_SCHEMA = {
    "name": "lookup_college",
    "description": (
        "Look up authoritative U.S. Department of Education data for a specific "
        "college: annual cost of attendance, average net price, median graduate "
        "debt, median earnings 10 years out, and 4-year completion rate. Use this "
        "for any factual question about what a named college costs or its outcomes. "
        "If a value comes back null/unavailable, tell the user it is unavailable — "
        "do not estimate or invent it."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "College name or partial name, e.g. 'San Jose State'",
            }
        },
        "required": ["name"],
    },
}


if __name__ == "__main__":
    import json

    print(json.dumps(lookup_college("San Jose State University"), indent=2))
