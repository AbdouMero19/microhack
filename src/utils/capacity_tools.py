from typing import Dict, List, Optional
import os
import requests
from dotenv import load_dotenv, find_dotenv
from langchain_core.tools import tool
from src.utils.token_store import load_tokens
import datetime


load_dotenv(find_dotenv())


def _get_auth():
    tokens = load_tokens()
    access_token = (tokens.get("API_ACCESS_TOKEN") or os.getenv("API_ACCESS_TOKEN", "")).strip()
    refresh_token = (tokens.get("API_REFRESH_TOKEN") or os.getenv("API_REFRESH_TOKEN", "")).strip()
    csrf_token = (tokens.get("API_CSRF_TOKEN") or os.getenv("API_CSRF_TOKEN", "")).strip()

    headers = {"Accept": "application/json"}
    if csrf_token:
        headers["X-CSRF-Token"] = csrf_token

    cookies = {}
    if access_token:
        cookies["access-token"] = access_token
    if refresh_token:
        cookies["refresh-token"] = refresh_token
    if csrf_token:
        cookies["csrf-token"] = csrf_token

    return headers, cookies

@tool
def communicate_with_user(
    message: str,
    needs_followup: bool,
    missing_fields: Optional[List[str]] = None
):
    """
    Use this tool to send a message to the user.
    """
    print("🔧 Tool called: communicate_with_user")
    return {
        "type": "communication",
        "message": message,
        "needs_followup": needs_followup,
        "missing_fields": missing_fields or []
    }


@tool
def get_terminals_map() -> Dict[str, str]:
    """
    Fetch terminals and return a mapping of terminal name -> terminal id.
    Uses GET /api/terminals
    """
    print("🔧 Tool called: get_terminals_map")
    base_url = os.getenv("API_BASE_URL", "http://10.16.29.94:3000").strip()
    if not base_url.startswith("http://") and not base_url.startswith("https://"):
        base_url = f"http://{base_url}"

    url = f"{base_url}/api/terminals"
    headers, cookies = _get_auth()

    try:
        resp = requests.get(url, headers=headers, cookies=cookies, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"❌ get_terminals_map failed: {exc}")
        return {}

    terminals = data.get("terminals", []) if isinstance(data, dict) else []
    result: Dict[str, str] = {}
    for terminal in terminals:
        term_id = terminal.get("id")
        name = terminal.get("name") or terminal.get("code")
        if term_id and name:
            result[str(name)] = str(term_id)

    return result

@tool
def get_capacity_summary(date: str = datetime.datetime.now().strftime("%Y-%m-%d"), terminal_id: str = "ALL"):
    """
    [OPERATOR TOOL] Returns the density schedule for the terminal.
    Uses GET /api/analytics/terminals/:id/day-summary
    """
    print("🔧 Tool called: get_capacity_summary")
    base_url = os.getenv("API_BASE_URL", "http://10.16.29.94:3000").strip()
    if not base_url.startswith("http://") and not base_url.startswith("https://"):
        base_url = f"http://{base_url}"

    terminal_path = terminal_id if terminal_id else "all"
    url = f"{base_url}/api/analytics/terminals/{terminal_path}/day-summary"

    headers, cookies = _get_auth()

    params = {"date": date}

    try:
        resp = requests.get(url, headers=headers, cookies=cookies, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"❌ get_terminal_schedule failed: {exc}")
        return f"--- SCHEDULE REPORT FOR {date} (Terminal {terminal_id}) ---\nNo data available."

    output = [f"--- SCHEDULE REPORT FOR {date} (Terminal {terminal_id}) ---"]

    summaries = data.get("summaries", [])
    if not isinstance(summaries, list) or not summaries:
        return "\n".join(output + ["No data available."])

    # If terminal_id is "ALL", show each terminal section
    for summary in summaries:
        terminal = summary.get("terminal", {})
        terminal_code = terminal.get("code") or terminal.get("name") or "UNKNOWN"
        output.append(f"\nTerminal {terminal_code}:")

        slots = summary.get("slots", [])
        if not isinstance(slots, list) or not slots:
            output.append("  No slots available.")
            continue

        for slot in slots:
            start_time = slot.get("startTime")
            end_time = slot.get("endTime")
            booked = slot.get("booked", 0)
            capacity = slot.get("capacity", 0)
            available = slot.get("available", 0)
            is_available = slot.get("isAvailable", True)

            if not is_available or available <= 0:
                status = "FULL"
            else:
                status = "AVAILABLE"

            output.append(
                f"  {start_time} - {end_time} | booked: {booked} | available: {available} | max: {capacity} | status: {status}"
            )

    return "\n".join(output)


@tool
def get_terminal_details(date: str = datetime.datetime.now().strftime("%Y-%m-%d"), terminal_id: str = "ALL"):
    """
    [OPERATOR TOOL] Returns the density schedule for the terminal.
    Uses GET /api/analytics/terminals/:id/day-summary
    """
    print("🔧 Tool called: get_terminal_details")
    base_url = os.getenv("API_BASE_URL", "http://10.16.29.94:3000").strip()
    if not base_url.startswith("http://") and not base_url.startswith("https://"):
        base_url = f"http://{base_url}"

    terminal_path = terminal_id if terminal_id else "all"
    url = f"{base_url}/api/analytics/terminals/{terminal_path}/day-summary"

    headers, cookies = _get_auth()

    params = {"date": date}

    try:
        resp = requests.get(url, headers=headers, cookies=cookies, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"❌ get_terminal_schedule failed: {exc}")
        return f"--- SCHEDULE REPORT FOR {date} (Terminal {terminal_id}) ---\nNo data available."

    output = [f"--- SCHEDULE REPORT FOR {date} (Terminal {terminal_id}) ---"]

    summaries = data.get("summaries", [])
    if not isinstance(summaries, list) or not summaries:
        return "\n".join(output + ["No data available."])

    # If terminal_id is "ALL", show each terminal section
    for summary in summaries:
        terminal = summary.get("terminal", {})
        terminal_code = terminal.get("code") or terminal.get("name") or "UNKNOWN"
        output.append(f"\nTerminal {terminal_code}:")

        slots = summary.get("slots", [])
        if not isinstance(slots, list) or not slots:
            output.append("  No slots available.")
            continue

        for slot in slots:
            start_time = slot.get("startTime")
            end_time = slot.get("endTime")
            booked = slot.get("booked", 0)
            capacity = slot.get("capacity", 0)
            available = slot.get("available", 0)
            is_available = slot.get("isAvailable", True)

            if not is_available or available <= 0:
                status = "FULL"
            else:
                status = "AVAILABLE"

            output.append(
                f"  {start_time} - {end_time} | booked: {booked} | available: {available} | max: {capacity} | status: {status}"
            )

    return "\n".join(output)