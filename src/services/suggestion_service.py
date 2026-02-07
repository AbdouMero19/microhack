"""
Suggestion service — fetches capacity data for the current week
and uses the LLM to generate short actionable admin suggestions.
Completely standalone, not part of the AI chatbot graph.
"""
import datetime
from src.utils.api_client import api_get
from src.models.model import get_llm, _rate_limit_wait


def _week_range() -> tuple[str, str]:
    """Return (start_date, end_date) for the current week (Mon–Sun)."""
    today = datetime.date.today()
    monday = today - datetime.timedelta(days=today.weekday())
    sunday = monday + datetime.timedelta(days=6)
    return monday.strftime("%Y-%m-%d"), sunday.strftime("%Y-%m-%d")


def _fetch_overview() -> dict:
    """GET /api/analytics/overview — system-wide stats."""
    try:
        resp = api_get("/api/analytics/overview")
        return resp.json().get("overview", {})
    except Exception as exc:
        print(f"[suggestions] overview fetch failed: {exc}")
        return {}


def _fetch_utilization(start: str, end: str) -> list:
    """GET /api/analytics/capacity/utilization — per-terminal utilization for date range."""
    try:
        resp = api_get(
            "/api/analytics/capacity/utilization",
            params={"startDate": start, "endDate": end},
        )
        return resp.json().get("utilization", [])
    except Exception as exc:
        print(f"[suggestions] utilization fetch failed: {exc}")
        return []


def _fetch_day_summary(date: str) -> list:
    """GET /api/analytics/terminals/all/day-summary — slot-level summary for all terminals."""
    try:
        resp = api_get(
            "/api/analytics/terminals/all/day-summary",
            params={"date": date},
        )
        return resp.json().get("summaries", [])
    except Exception as exc:
        print(f"[suggestions] day-summary fetch failed: {exc}")
        return []


def _build_data_snapshot() -> str:
    """Gather all relevant data and format it as a text block for the LLM."""
    today = datetime.date.today().strftime("%Y-%m-%d")
    start, end = _week_range()

    overview = _fetch_overview()
    utilization = _fetch_utilization(start, end)
    today_summary = _fetch_day_summary(today)

    parts = [f"=== SYSTEM OVERVIEW (as of {today}) ==="]
    if overview:
        for k, v in overview.items():
            parts.append(f"  {k}: {v}")
    else:
        parts.append("  No overview data available.")

    parts.append(f"\n=== CAPACITY UTILIZATION THIS WEEK ({start} → {end}) ===")
    if utilization:
        for item in utilization:
            name = item.get("name", item.get("key", "?"))
            rate = item.get("utilizationRate", 0)
            booked = item.get("bookedCapacity", 0)
            total = item.get("totalCapacity", 0)
            slots = item.get("slotsCount", 0)
            parts.append(
                f"  {name}: {rate}% utilization | booked {booked}/{total} | {slots} slots"
            )
    else:
        parts.append("  No utilization data available.")

    parts.append(f"\n=== TODAY'S SLOT BREAKDOWN ({today}) ===")
    if today_summary:
        for summary in today_summary:
            terminal = summary.get("terminal", {})
            code = terminal.get("code") or terminal.get("name") or "?"
            slots = summary.get("slots", [])
            full_count = sum(1 for s in slots if not s.get("isAvailable", True) or s.get("available", 0) <= 0)
            total_slots = len(slots)
            parts.append(f"  Terminal {code}: {full_count}/{total_slots} slots FULL")
    else:
        parts.append("  No slot data available for today.")

    return "\n".join(parts)


SUGGESTION_PROMPT = """You are a port logistics advisor for a terminal management system administrator.

Based on the data below, generate 3-5 short, actionable suggestions for the admin.

Focus on:
- Terminals with very HIGH utilization (>85%): suggest increasing capacity (more trucks per slot, longer hours, or extra slots)
- Terminals with very LOW utilization (<30%): suggest reducing capacity, reassigning resources, or temporarily closing
- If ALL terminals are consistently overloaded: suggest adding a new terminal
- If a terminal is repeatedly at 0% or has no bookings: suggest closing it or investigating why
- Any imbalances between terminals (one overloaded while another is empty)

Keep each suggestion to 1-2 sentences. Be specific — mention terminal names and numbers.
Do NOT use markdown headers. Use plain numbered list.

DATA:
{data}

SUGGESTIONS:"""


def generate_suggestions() -> dict:
    """
    Main entry point: fetch data, call LLM, return suggestions.
    Returns {"suggestions": str, "data_snapshot": str, "generated_at": str}
    """
    print("[suggestions] Fetching capacity data...")
    data_snapshot = _build_data_snapshot()
    print(f"[suggestions] Data snapshot:\n{data_snapshot[:300]}...")

    prompt = SUGGESTION_PROMPT.format(data=data_snapshot)

    llm = get_llm(model_type="small", temperature=0.3)
    _rate_limit_wait()

    print("[suggestions] Calling LLM for suggestions...")
    response = llm.invoke(prompt)
    suggestions_text = response.content.strip()

    return {
        "suggestions": suggestions_text,
        "data_snapshot": data_snapshot,
        "generated_at": datetime.datetime.now().isoformat(),
    }
