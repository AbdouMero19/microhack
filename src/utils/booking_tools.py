import json
import os
import datetime
from typing import List, Optional
import requests
from dotenv import load_dotenv, find_dotenv
from langchain_core.tools import tool
from src.utils.token_store import load_tokens, save_tokens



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

    save_tokens(access_token=access_token, refresh_token=refresh_token, csrf_token=csrf_token)

    if access_token:
        os.environ["API_ACCESS_TOKEN"] = access_token
    if refresh_token:
        os.environ["API_REFRESH_TOKEN"] = refresh_token
    if csrf_token:
        os.environ["API_CSRF_TOKEN"] = csrf_token

    return True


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
def get_bookings_by_user(
    user_id: str,
    user_role: str = "CARRIER",
    status: Optional[str] = None,
    terminal_id: Optional[str] = None,
    start_date: Optional[str] = datetime.datetime.now().strftime("%Y-%m-%d"),
    end_date: Optional[str] = (datetime.datetime.now() + datetime.timedelta(days=7)).strftime("%Y-%m-%d"),
):
    """
    Fetch the current user's bookings from the backend API.
    user_id and user_role are injected by the system; do not guess them.

    Args:
        status: Filter by booking status. Must be one of: PENDING, CONFIRMED, CONSUMED, CANCELLED, REJECTED (UPPERCASE).
        terminal_id: Filter by terminal UUID.
        start_date: Filter from date (YYYY-MM-DD format).
        end_date: Filter to date (YYYY-MM-DD format).

    Returns a list of bookings with id, status, date, time, terminal, and truck plate.
    """
    print("🔧 Tool called: get_bookings_by_user")
    base_url = _normalize_base_url()

    def _normalize_date_value(value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        lowered = value.strip().lower()
        today = datetime.date.today()
        if lowered == "today":
            return today.strftime("%Y-%m-%d")
        if lowered == "tomorrow":
            return (today + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        if lowered == "yesterday":
            return (today - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        return value

    # Normalize status to UPPERCASE to match backend Prisma enum
    normalized_status = status.upper().strip() if status else None
    start_date = _normalize_date_value(start_date)
    end_date = _normalize_date_value(end_date)

    query = {
        "userId": user_id ,
        "role": user_role,
        "status": normalized_status,
        "terminalId": terminal_id,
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
        return "Failed to fetch bookings. Please try again."
    bookings = data.get("bookings", []) 

    if not bookings:
        return "No bookings found matching your filters."

    # Normalize to useful fields for the LLM
    normalized = []
    for booking in bookings:
        booking_id = booking.get("id") or booking.get("bookingId") or "UNKNOWN"
        b_status = booking.get("status", "UNKNOWN")
        time_slot = booking.get("timeSlot", {}) or {}
        slot_date = time_slot.get("date", "")
        # Extract just the date part if it's a full ISO datetime
        if slot_date and "T" in str(slot_date):
            slot_date = str(slot_date).split("T")[0]
        start_time = time_slot.get("startTime", "")
        end_time = time_slot.get("endTime", "")
        terminal = booking.get("terminal", {}) or {}
        terminal_name = terminal.get("name") or terminal.get("code") or ""
        truck = booking.get("truck", {}) or {}
        plate = truck.get("plateNumber", "")

        normalized.append(
            f"- [{b_status}] {slot_date} {start_time}-{end_time} | Terminal: {terminal_name} | Truck: {plate} | ID: {booking_id}"
        )

    max_items = 15
    total = len(normalized)
    result = "\n".join(normalized[:max_items])
    if total > max_items:
        result += f"\n...and {total - max_items} more bookings."
    return result

@tool
def check_availability(terminal_id: str, start_date: str, end_date: str):
    """Check slot availability for a terminal over a date range.
    Returns a human-readable report of all available slots per day.

    Args:
        terminal_id: Terminal UUID (use get_terminals_map to resolve names to IDs).
        start_date: Start date in YYYY-MM-DD format.
        end_date: End date in YYYY-MM-DD format.

    Returns a formatted string with available slots per day.
    """
    print("🔧 Tool called: check_availability")
    base_url = _normalize_base_url()

    url = f"{base_url}/api/slots/available"
    params = {
        "terminalId": terminal_id,
        "startDate": start_date,
        "endDate": end_date,
    }

    headers, cookies = _get_auth()

    try:
        resp = requests.get(url, headers=headers, cookies=cookies, params=params, timeout=15)
        if resp.status_code == 401:
            if _refresh_tokens():
                headers, cookies = _get_auth()
                resp = requests.get(url, headers=headers, cookies=cookies, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"❌ check_availability failed: {exc}")
        return "Failed to check availability. Please try again."

    if not isinstance(data, dict):
        return "No availability data returned."

    availability = data.get("availability", [])
    if not isinstance(availability, list) or not availability:
        return "No availability data found for the given dates."

    output = [f"--- AVAILABILITY REPORT: {start_date} to {end_date} ---"]

    for day in availability:
        day_date = day.get("date", "unknown")

        if day.get("isClosed"):
            output.append(f"\n📅 {day_date}: ❌ TERMINAL CLOSED")
            continue

        slots = day.get("slots", [])
        if not isinstance(slots, list) or not slots:
            output.append(f"\n📅 {day_date}: No slots configured.")
            continue

        total_capacity = 0
        total_available = 0
        full_slots = []
        low_slots = []   # < 30% remaining
        best_slot = None
        best_avail = 0

        slot_lines = []
        for slot in slots:
            s_time = slot.get("startTime") or slot.get("start_time", "")
            e_time = slot.get("endTime") or slot.get("end_time", "")
            is_avail = slot.get("isAvailable", True)
            avail = slot.get("availableCapacity", slot.get("available", 0))
            cap = slot.get("capacity", slot.get("maxCapacity", avail))

            total_capacity += cap
            total_available += avail if (is_avail and avail > 0) else 0

            if not is_avail or avail <= 0:
                full_slots.append(f"{s_time}-{e_time}")
                slot_lines.append(f"  {s_time}-{e_time} | FULL ❌")
            else:
                pct = (avail / cap * 100) if cap > 0 else 0
                if pct < 30:
                    low_slots.append(f"{s_time}-{e_time} ({avail}/{cap})")
                    slot_lines.append(f"  {s_time}-{e_time} | {avail}/{cap} slots ⚠️")
                else:
                    slot_lines.append(f"  {s_time}-{e_time} | {avail}/{cap} slots ✅")

                if avail > best_avail:
                    best_avail = avail
                    best_slot = f"{s_time}-{e_time}"

        # Day summary header
        saturation = ((total_capacity - total_available) / total_capacity * 100) if total_capacity > 0 else 0
        status_icon = "🟢" if saturation < 50 else ("🟡" if saturation < 80 else "🔴")
        output.append(f"\n📅 {day_date} — {status_icon} {saturation:.0f}% booked | {total_available}/{total_capacity} slots free")

        # Slot details
        output.extend(slot_lines)

        # Day insights
        if best_slot:
            output.append(f"  💡 Best slot: {best_slot} ({best_avail} available)")
        if full_slots:
            output.append(f"  ⛔ Full: {', '.join(full_slots)}")
        if low_slots:
            output.append(f"  ⚠️ Low availability: {', '.join(low_slots)}")

    return "\n".join(output)

@tool
def prepare_booking_form(date: str, time: str, terminal: str):
    """
    [CARRIER TOOL] Generates structured UI payload to open the booking form.
    Only call this when date, time, and terminal are ALL provided.
    
    Args:
        date: Booking date in YYYY-MM-DD format.
        time: Booking start time in HH:mm format.
        terminal: Terminal name or ID.
    
    Returns a JSON string with ui_action and prefill data.
    """
    print("🔧 Tool called: prepare_booking_form")
    return json.dumps({
        "ui_action": "OPEN_BOOKING_FORM",
        "prefill": {
            "date": date,
            "time": time,
            "terminal": terminal
        }
    })

@tool
def get_terminal_schedule(date: str = datetime.datetime.now().strftime("%Y-%m-%d"), terminal_id: str = "ALL"):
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
