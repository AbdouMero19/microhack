import json
import os
from typing import List, Optional
import requests
from dotenv import load_dotenv, find_dotenv, set_key
from langchain_core.tools import tool


# Load .env from workspace if present
load_dotenv(find_dotenv())


def _normalize_base_url() -> str:
    base_url = os.getenv("API_BASE_URL", "http://10.16.29.94:3000").strip()
    if not base_url.startswith("http://") and not base_url.startswith("https://"):
        base_url = f"http://{base_url}"
    return base_url.rstrip("/")


def _refresh_tokens() -> bool:
    """Attempt to refresh access token using refresh-token cookie."""
    base_url = _normalize_base_url()
    url = f"{base_url}/api/auth/refresh"

    headers, cookies = _get_auth()

    try:
        resp = requests.post(url, headers=headers, cookies=cookies, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"❌ refresh token failed: {exc}")
        return False

    access_token = resp.cookies.get("access-token")
    refresh_token = resp.cookies.get("refresh-token")
    csrf_token = resp.cookies.get("csrf-token")

    dotenv_path = find_dotenv() or ".env"

    if access_token:
        set_key(dotenv_path, "API_ACCESS_TOKEN", access_token)
        os.environ["API_ACCESS_TOKEN"] = access_token
    if refresh_token:
        set_key(dotenv_path, "API_REFRESH_TOKEN", refresh_token)
        os.environ["API_REFRESH_TOKEN"] = refresh_token
    if csrf_token:
        set_key(dotenv_path, "API_CSRF_TOKEN", csrf_token)
        os.environ["API_CSRF_TOKEN"] = csrf_token

    return True


def _get_auth():
    access_token = os.getenv("API_ACCESS_TOKEN", "").strip()
    refresh_token = os.getenv("API_REFRESH_TOKEN", "").strip()
    csrf_token = os.getenv("API_CSRF_TOKEN", "").strip()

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


def get_bookings_by_user(
    user_id: str,
    status: Optional[str] = None,
    terminal_id: Optional[str] = None,
    carrier_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    """
    Fetch bookings from the backend API.
    Backend enforces role-based access and filtering.
    """
    print("🔧 Tool called: get_bookings_by_user")
    base_url = _normalize_base_url()

    query = {
        "status": status,
        "terminalId": terminal_id,
        "carrierId": carrier_id,
        "startDate": start_date,
        "endDate": end_date,
    }
    query = {k: v for k, v in query.items() if v}
    url = f"{base_url}/api/bookings"

    headers, cookies = _get_auth()

    try:
        resp = requests.get(url, headers=headers, cookies=cookies, params=query, timeout=15)
        if resp.status_code == 401:
            if _refresh_tokens():
                headers, cookies = _get_auth()
                resp = requests.get(url, headers=headers, cookies=cookies, params=query, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"❌ get_bookings_by_user failed: {exc}")
        return []

    bookings = data.get("bookings", []) if isinstance(data, dict) else []

    # Normalize to the minimal fields expected by the agent UI
    normalized = []
    for booking in bookings:
        booking_id = booking.get("id") or booking.get("bookingId") or "UNKNOWN"
        time_slot = booking.get("timeSlot", {}) or {}
        time_label = time_slot.get("startTime") or booking.get("time") or ""
        normalized.append({"booking_id": booking_id, "time": time_label})

    return normalized


def check_availability(terminal: str, date: str, time: str):
    """Checks slot availability via backend /api/slots/available."""
    print("🔧 Tool called: check_availability")
    base_url = _normalize_base_url()

    url = f"{base_url}/api/slots/available"
    params = {
        "terminalId": terminal,
        "startDate": date,
        "endDate": date,
    }

    headers, cookies = _get_auth()

    try:
        resp = requests.get(url, headers=headers, cookies=cookies, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"❌ check_availability failed: {exc}")
        return "SLOT_UNAVAILABLE"

    if not isinstance(data, dict):
        return "SLOT_UNAVAILABLE"

    availability = data.get("availability", [])
    if not isinstance(availability, list):
        return "SLOT_UNAVAILABLE"

    # Find the matching day
    for day in availability:
        if day.get("date") != date:
            continue

        # If the terminal is closed for the date
        if day.get("isClosed"):
            return "TERMINAL_CLOSED"

        slots = day.get("slots", [])
        if not isinstance(slots, list):
            return "SLOT_UNAVAILABLE"

        # Match the requested start time (HH:mm)
        for slot in slots:
            start_time = slot.get("startTime") or slot.get("start_time")
            if start_time != time:
                continue

            # Check availability and capacity
            is_available = slot.get("isAvailable", True)
            available_capacity = slot.get("availableCapacity", 0)

            if is_available and available_capacity > 0:
                return "SLOT_AVAILABLE"
            return "SLOT_FULL"

    return "SLOT_UNAVAILABLE"

@tool
def prepare_booking_form(date: str, time: str, truck_plate: str, terminal: str = "A"):
    """
    [CARRIER TOOL] Checks availability and triggers the UI form.
    """
    print("🔧 Tool called: prepare_booking_form")
    status = check_availability(terminal, date, time)
    if status in {"SLOT_FULL", "TERMINAL_CLOSED", "SLOT_UNAVAILABLE"}:
        return json.dumps({
            "ui_action": None,
            "prefill": {}
        })

    return json.dumps({
        "ui_action": "OPEN_BOOKING_FORM",
        "prefill": {
            "date": date,
            "time": time,
            "plate": truck_plate,
            "terminal": terminal
        }
    })

@tool
def get_terminal_schedule(date: str = "TODAY", terminal_id: str = "ALL"):
    """
    [OPERATOR TOOL] Returns the density schedule for the terminal.
    Uses GET /api/analytics/terminals/:id/day-summary
    """
    print("🔧 Tool called: get_terminal_schedule")
    base_url = _normalize_base_url()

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
