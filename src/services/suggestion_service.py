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
    today = datetime.date.today()
    today_str = today.strftime("%Y-%m-%d")
    start, end = _week_range()

    overview = _fetch_overview()
    utilization = _fetch_utilization(start, end)

    # Fetch day-summary for every day of the week
    monday = today - datetime.timedelta(days=today.weekday())
    week_days = [(monday + datetime.timedelta(days=i)) for i in range(7)]

    parts = [f"=== SYSTEM OVERVIEW (as of {today_str}) ==="]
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

    parts.append(f"\n=== DAILY SLOT BREAKDOWN (week of {start} → {end}) ===")
    for day in week_days:
        day_str = day.strftime("%Y-%m-%d")
        day_label = "TODAY" if day == today else day.strftime("%A")
        summaries = _fetch_day_summary(day_str)

        parts.append(f"\n  [{day_str} — {day_label}]")
        if summaries:
            for summary in summaries:
                terminal = summary.get("terminal", {})
                code = terminal.get("code") or terminal.get("name") or "?"
                slots = summary.get("slots", [])
                total_slots = len(slots)
                full_count = sum(1 for s in slots if not s.get("isAvailable", True) or s.get("available", 0) <= 0)
                total_booked = sum(s.get("booked", 0) for s in slots)
                total_capacity = sum(s.get("capacity", 0) for s in slots)
                day_rate = round((total_booked / total_capacity * 100), 1) if total_capacity > 0 else 0
                parts.append(
                    f"    Terminal {code}: {full_count}/{total_slots} slots FULL | booked {total_booked}/{total_capacity} ({day_rate}%)"
                )
        else:
            parts.append(f"    No data available.")

    return "\n".join(parts)


SUGGESTION_PROMPT = """You are a port logistics advisor for a terminal management system administrator.

You are given a FULL WEEK of capacity data (day-by-day slot breakdowns, overall utilization, and system overview).
Analyze trends across the entire week before making suggestions.

Generate 3-5 short, actionable suggestions for the admin.

Focus on:
- Terminals with consistently HIGH utilization (>85%) across multiple days: suggest increasing capacity (more trucks per slot, longer hours, or extra slots)
- Terminals with consistently LOW utilization (<30%) across multiple days: suggest reducing capacity, reassigning resources, or temporarily closing
- Day-of-week patterns (e.g., weekends always empty, mid-week always full): suggest adjusting capacity per day
- If ALL terminals are consistently overloaded most days: suggest adding a new terminal
- If a terminal has 0% or no bookings for most of the week: suggest closing it or investigating why
- Imbalances between terminals (one overloaded while another is empty on the same days)
- Sudden spikes or drops on specific days that may need attention

Keep each suggestion to 1-2 sentences. Be specific — mention terminal names, day patterns, and numbers.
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
